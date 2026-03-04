"""train_crnn.py — Train the CRNN (VGG16+Att+BiLSTM+CTC)
=======================================================
Supports SynthText dataset format:
  annotations.txt  →  ./croppedimages/.../img.jpg LABEL

Usage:
  venv_torch\Scripts\python train_crnn.py \
      --annotations path/to/annotations.txt \
      --root path/to/SynthText_cropped \
      --data_percent 10 --epochs 4 --batch 16

GTX 1050 Ti recommended settings:
  --data_percent 10   (~700K samples, ~9.7h/epoch → 4 epochs ≈ 39h)
  --epochs 4
  --batch 16          (safe ceiling for 4 GB VRAM with VGG backbone)
  --lr 1e-4

CRITICAL NOTE: preprocessing here must exactly match ocr_pipeline.py inference.
  Both use: CLAHE → 4× LANCZOS upscale → unsharp mask → resize H=32 → [-1,1] norm
"""

import os, sys, argparse, random
from pathlib import Path
import time

import cv2
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import Dataset, DataLoader

sys.path.insert(0, str(Path(__file__).parent))
from ocr_pipeline import build_crnn_model, VOCAB, BLANK_IDX, MODELS_DIR


# ══════════════════════════════════════════════════════════════════════════════
#  Preprocessing  — MUST match _crnn_worker.py / ocr_pipeline.py exactly
# ══════════════════════════════════════════════════════════════════════════════

def preprocess_crop(img_bgr: np.ndarray, target_h: int = 32) -> np.ndarray:
    """
    Simple resize — identical to _crnn_worker.py inference path.
    Clean SynthText / digital CV text needs no CLAHE or upscaling.
    MUST stay in sync with _crnn_worker.py preprocess().
    """
    h, w = img_bgr.shape[:2]
    if h == 0 or w == 0:
        return np.zeros((1, target_h, 8), dtype=np.float32)
    new_w   = max(int(w * target_h / max(h, 1)), 8)
    resized = cv2.resize(img_bgr, (new_w, target_h), interpolation=cv2.INTER_CUBIC)
    gray    = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
    norm    = (gray.astype(np.float32) / 255.0 - 0.5) / 0.5
    return norm[np.newaxis, ...]   # [1, H, W]


# ══════════════════════════════════════════════════════════════════════════════
#  Dataset
# ══════════════════════════════════════════════════════════════════════════════

class SynthTextDataset(Dataset):
    """
    Builds synthetic LINE crops on-the-fly by horizontally concatenating
    2–5 consecutive word crops from the annotations list.

    This means:
      - Zero preprocessing / disk writes
      - Model trains on variable-width multi-word inputs
      - Matches the line-level detection output at inference
    """
    def __init__(self, samples, augment=False, min_words=2, max_words=5):
        self.samples   = samples
        self.augment   = augment
        self.min_words = min_words
        self.max_words = max_words

    def __len__(self):
        return len(self.samples)

    def _augment(self, gray: np.ndarray) -> np.ndarray:
        alpha = random.uniform(0.85, 1.15)
        beta  = random.randint(-10, 10)
        gray  = np.clip(alpha * gray + beta, 0, 255).astype(np.uint8)
        if random.random() > 0.5:
            noise = np.random.randn(*gray.shape).astype(np.float32) * 4
            gray  = np.clip(gray.astype(np.float32) + noise, 0, 255).astype(np.uint8)
        return gray

    def _load(self, idx) -> np.ndarray:
        img = cv2.imread(str(self.samples[idx][0]))
        if img is None:
            img = np.ones((32, 64, 3), np.uint8) * 255
        if self.augment:
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            gray = self._augment(gray)
            img  = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
        return img

    def __getitem__(self, idx):
        # Pick how many words to stitch into this fake line
        n_words = random.randint(self.min_words, self.max_words)

        # Gather consecutive samples (wrap around at dataset end)
        indices = [(idx + i) % len(self.samples) for i in range(n_words)]
        imgs    = [self._load(i) for i in indices]
        labels  = [self.samples[i][1] for i in indices]

        # Resize all crops to the same height (32px), preserve aspect ratio
        TARGET_H  = 32
        gap_w     = random.randint(3, 12)  # randomise — covers 3px (tight CV) to 12px (loose)
        resized   = []
        for img in imgs:
            h, w = img.shape[:2]
            new_w = max(int(w * TARGET_H / max(h, 1)), 8)
            resized.append(cv2.resize(img, (new_w, TARGET_H),
                                      interpolation=cv2.INTER_CUBIC))

        # Build gap image (white)
        gap = np.ones((TARGET_H, gap_w, 3), dtype=np.uint8) * 255

        # Stitch: word | gap | word | gap | ...
        strips = []
        for i, r in enumerate(resized):
            strips.append(r)
            if i < len(resized) - 1:
                strips.append(gap)
        line_img = np.concatenate(strips, axis=1)   # [32, W_total, 3]

        # Preprocess
        gray = cv2.cvtColor(line_img, cv2.COLOR_BGR2GRAY)
        norm = (gray.astype(np.float32) / 255.0 - 0.5) / 0.5
        tensor = torch.tensor(norm[np.newaxis, ...])  # [1, 32, W]

        # Join labels with space
        full_label = " ".join(labels)
        encoded    = [VOCAB.index(c) for c in full_label if c in VOCAB]
        if not encoded:
            encoded = [0]

        return tensor, torch.tensor(encoded, dtype=torch.long), len(encoded)


def collate_fn(batch):
    imgs, labels, lengths = zip(*batch)
    max_w  = max(i.shape[-1] for i in imgs)
    padded = torch.zeros(len(imgs), 1, imgs[0].shape[-2], max_w)
    for i, img in enumerate(imgs):
        padded[i, :, :, :img.shape[-1]] = img
    return padded, torch.cat(labels), torch.tensor(lengths, dtype=torch.long)


# ══════════════════════════════════════════════════════════════════════════════
#  Annotation loader
# ══════════════════════════════════════════════════════════════════════════════

def load_annotations(ann_file, root, verbose=False):
    root     = Path(root)
    samples, skipped = [], 0
    if verbose:
        print(f"[Dataset] annotation file : {ann_file}")
        print(f"[Dataset] root directory  : {root}")
    with open(ann_file, encoding="utf-8", errors="ignore") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = line.split(None, 1)
            if len(parts) != 2:
                continue
            rel_path, label = parts
            rel_path = rel_path.lstrip("./").replace("/", os.sep)
            img_path = root / rel_path
            if not img_path.exists():
                skipped += 1
                continue
            label = label.strip().strip(">").strip()
            if label:
                samples.append((img_path, label))
    print(f"[Dataset] {len(samples):,} samples loaded  ({skipped:,} skipped / missing)")
    return samples


# ══════════════════════════════════════════════════════════════════════════════
#  Training loop
# ══════════════════════════════════════════════════════════════════════════════

def train(args):
    print("\n" + "="*70)
    print("[Train] CRNN Training")
    print("="*70)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"[Train] Device : {device}")

    if device.type == "cuda":
        props = torch.cuda.get_device_properties(0)
        total_mem = props.total_memory / 1024**3
        print(f"[Train] GPU    : {props.name}  ({total_mem:.1f} GB VRAM)")
        if args.batch > 16 and total_mem < 5:
            print(f"[Warn]  batch={args.batch} may OOM on {total_mem:.1f} GB — "
                  f"recommended --batch 16")

    # ── Load & subset data ───────────────────────────────────────────────────
    all_samples = load_annotations(args.annotations, args.root, verbose=args.verbose)
    random.shuffle(all_samples)

    n = max(int(len(all_samples) * args.data_percent / 100), 10)
    all_samples = all_samples[:n]
    print(f"[Train] Using {args.data_percent}% → {n:,} samples")

    split     = int(n * 0.95)
    train_set = SynthTextDataset(all_samples[:split], augment=True)
    val_set   = SynthTextDataset(all_samples[split:], augment=False)

    # num_workers=2 is safe on Windows when guarded by __main__
    # pin_memory gives a small throughput boost on CUDA
    use_pin = device.type == "cuda"
    train_dl = DataLoader(train_set, batch_size=args.batch, shuffle=True,
                          collate_fn=collate_fn, num_workers=2,
                          pin_memory=use_pin, persistent_workers=True)
    val_dl   = DataLoader(val_set,   batch_size=args.batch, shuffle=False,
                          collate_fn=collate_fn, num_workers=2,
                          pin_memory=use_pin, persistent_workers=True)
    print(f"[Train] {len(train_set):,} train / {len(val_set):,} val")

    # ── Model ────────────────────────────────────────────────────────────────
    model = build_crnn_model().to(device)
    if args.weights and os.path.exists(args.weights):
        state = torch.load(args.weights, map_location=device)
        if isinstance(state, dict) and "model_state_dict" in state:
            state = state["model_state_dict"]
        model.load_state_dict(state)
        print(f"[Model] Resumed from {args.weights}")
    else:
        print(f"[Model] Training from scratch")

    # ── Optimiser & scheduler ────────────────────────────────────────────────
    ctc_loss  = nn.CTCLoss(blank=BLANK_IDX, zero_infinity=True)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(
        optimizer, T_max=args.epochs, eta_min=1e-6
    )

    save_best  = str(MODELS_DIR / "crnn_weights.pth")
    save_ckpt  = str(MODELS_DIR / "crnn_checkpoint_epoch{}.pth")
    best_val   = float("inf")

    print(f"[Train] Epochs={args.epochs}  batch={args.batch}  lr={args.lr}")
    print(f"[Train] Best model → {save_best}")
    print("="*70)

    for epoch in range(1, args.epochs + 1):
        # ── Train ────────────────────────────────────────────────────────────
        model.train()
        train_loss  = 0.0
        n_batches   = len(train_dl)
        epoch_start = time.time()
        last_log    = epoch_start

        print(f"\n[Epoch {epoch}/{args.epochs}] Training ({n_batches:,} batches)...")

        for step, (imgs, labels, lengths) in enumerate(train_dl):
            imgs   = imgs.to(device, non_blocking=True)
            labels = labels.to(device, non_blocking=True)

            logits = model(imgs)                              # [T, B, C]
            T, B, _ = logits.shape
            log_p  = nn.functional.log_softmax(logits, dim=-1)
            input_lengths = torch.full((B,), T, dtype=torch.long, device=device)

            loss = ctc_loss(log_p, labels, input_lengths, lengths.to(device))
            optimizer.zero_grad()
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 5.0)
            optimizer.step()
            train_loss += loss.item()

            now = time.time()
            if (step + 1) % 200 == 0 or now - last_log > 60:
                avg  = train_loss / (step + 1)
                done = (step + 1) / n_batches
                eta  = (now - epoch_start) / done * (1 - done)
                print(f"  step {step+1:>6}/{n_batches}  "
                      f"loss={avg:.4f}  "
                      f"elapsed={now - epoch_start:>6.0f}s  "
                      f"ETA={eta/60:>5.1f}m")
                last_log = now

        scheduler.step()

        # ── Validate ──────────────────────────────────────────────────────────
        model.eval()
        val_loss = 0.0
        with torch.no_grad():
            for imgs, labels, lengths in val_dl:
                imgs   = imgs.to(device, non_blocking=True)
                labels = labels.to(device, non_blocking=True)
                logits = model(imgs)
                T, B, _ = logits.shape
                log_p  = nn.functional.log_softmax(logits, dim=-1)
                input_lengths = torch.full((B,), T, dtype=torch.long, device=device)
                val_loss += ctc_loss(log_p, labels, input_lengths,
                                     lengths.to(device)).item()

        tl = train_loss / max(len(train_dl), 1)
        vl = val_loss   / max(len(val_dl),   1)
        epoch_time = time.time() - epoch_start
        print(f"[Epoch {epoch}/{args.epochs}] "
              f"train={tl:.4f}  val={vl:.4f}  "
              f"time={epoch_time/3600:.2f}h  "
              f"lr={scheduler.get_last_lr()[0]:.2e}")

        # ── Save checkpoint every epoch ───────────────────────────────────────
        ckpt_path = save_ckpt.format(epoch)
        torch.save({
            "epoch":            epoch,
            "model_state_dict": model.state_dict(),
            "optimizer_state":  optimizer.state_dict(),
            "train_loss":       tl,
            "val_loss":         vl,
        }, ckpt_path)
        print(f"  Checkpoint saved → {ckpt_path}")

        # ── Save best ─────────────────────────────────────────────────────────
        if vl < best_val:
            best_val = vl
            torch.save(model.state_dict(), save_best)
            print(f"  ✓ New best val={vl:.4f} — saved to {save_best}")

    print("\n" + "="*70)
    print(f"[Train] Done.  Best val loss: {best_val:.4f}")
    print(f"[Train] Weights → {save_best}")
    print("="*70)


# ══════════════════════════════════════════════════════════════════════════════
#  Entry point  (num_workers > 0 requires __main__ guard on Windows)
# ══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Train CRNN for CV OCR")
    ap.add_argument("--annotations", required=True,
                    help="Path to annotations.txt")
    ap.add_argument("--root",        required=True,
                    help="Root directory of SynthText cropped images")
    ap.add_argument("--epochs",       type=int,   default=4,
                    help="Epochs (default 4 → ~39h on GTX 1050 Ti)")
    ap.add_argument("--batch",        type=int,   default=16,
                    help="Batch size (default 16, safe for 4 GB VRAM)")
    ap.add_argument("--lr",           type=float, default=1e-4)
    ap.add_argument("--data_percent", type=int,   default=10,
                    help="Percent of dataset to use (default 10 → ~700K samples)")
    ap.add_argument("--weights",      default=None,
                    help="Resume from existing .pth checkpoint")
    ap.add_argument("--verbose",      action="store_true")
    train(ap.parse_args())