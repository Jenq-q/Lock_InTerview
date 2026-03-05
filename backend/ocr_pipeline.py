"""CV OCR Pipeline
===============
Architecture:
  1. YOLOv8   -> detect block regions from CV image
  2. OpenCV-CC / CRAFT -> detect word/text regions in each block crop
  3. CNN-VGG16 + Attention + Bi-LSTM + CTC -> character recognition (CRNN)

Model definition matches trained weights exactly:
  self.attention  (ChannelAttention)
  self.rnn        (nn.ModuleList with one LSTM)
  self.rnn2       (nn.ModuleList with one LSTM)
"""

import os, sys, json, time, subprocess, tempfile, shutil
import cv2
import numpy as np
from pathlib import Path
from PIL import Image

# Paths
ROOT          = Path(__file__).parent
TEMP_BLOCKS   = ROOT / "temp_blocks"
TEMP_WORDS    = ROOT / "temp_words"
MODELS_DIR    = ROOT / "models"
VENV_YOLO     = ROOT / "venv_yolo"
VENV_TORCH    = ROOT / "venv_torch"
METADATA_FILE = ROOT / "ocr_metadata.json"
DEBUG_REGIONS = ROOT / "debug_regions"
IS_WIN        = sys.platform == "win32"


def _venv_python(venv_path: Path) -> Path:
    if IS_WIN:
        return venv_path / "Scripts" / "python.exe"
    return venv_path / "bin" / "python"


for d in [TEMP_BLOCKS, TEMP_WORDS, MODELS_DIR, DEBUG_REGIONS]:
    d.mkdir(parents=True, exist_ok=True)


class NumpyEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, np.integer):  return int(obj)
        if isinstance(obj, np.floating): return float(obj)
        if isinstance(obj, np.ndarray):  return obj.tolist()
        return super().default(obj)


def _try_import(name):
    try:
        __import__(name)
        return True
    except ImportError:
        return False

HAS_ULTRALYTICS = _try_import("ultralytics")
HAS_TORCH       = _try_import("torch")
HAS_CRAFT       = _try_import("craft_text_detector")


# VOCAB / CTC
VOCAB     = " !\"#$%&'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\]^_`abcdefghijklmnopqrstuvwxyz{|}~"
BLANK_IDX = len(VOCAB)


# ══════════════════════════════════════════════════════════════════
#  BLOCK 1 - YOLOv8 Block Detection
# ══════════════════════════════════════════════════════════════════

def detect_blocks_yolo(image_path: str, model_path: str, conf: float = 0.25):
    if HAS_ULTRALYTICS:
        return _detect_blocks_direct(image_path, model_path, conf)
    return _detect_blocks_subprocess(image_path, model_path, conf)


def _detect_blocks_direct(image_path, model_path, conf):
    from ultralytics import YOLO
    model   = YOLO(model_path)
    results = model.predict(source=image_path, conf=conf, verbose=False)
    detections = []
    for r in results:
        names = r.names
        for box in r.boxes:
            x1, y1, x2, y2 = box.xyxy[0].tolist()
            detections.append({
                "label": names[int(box.cls)],
                "bbox":  [int(x1), int(y1), int(x2), int(y2)],
                "conf":  float(box.conf),
            })
    return detections


def _detect_blocks_subprocess(image_path, model_path, conf):
    script      = ROOT / "_yolo_worker.py"
    result_file = tempfile.mktemp(suffix=".json")
    py          = _venv_python(VENV_YOLO)
    if not py.exists():
        raise RuntimeError(f"venv_yolo not found at {VENV_YOLO}.")
    cmd = [str(py), str(script), image_path, model_path, str(conf), result_file]
    subprocess.run(cmd, check=True, capture_output=True)
    with open(result_file) as f:
        detections = json.load(f)
    os.unlink(result_file)
    return detections


# ══════════════════════════════════════════════════════════════════
#  BLOCK 2 - Crop & Save Blocks
# ══════════════════════════════════════════════════════════════════

def crop_and_save_blocks(image_path: str, detections: list, pad: int = 4):
    img    = cv2.imread(image_path)
    h, w   = img.shape[:2]
    counts = {}
    result = []
    for det in detections:
        label = det["label"]
        counts[label] = counts.get(label, 0) + 1
        x1, y1, x2, y2 = det["bbox"]
        x1 = max(0, x1 - pad);  y1 = max(0, y1 - pad)
        x2 = min(w, x2 + pad);  y2 = min(h, y2 + pad)
        crop  = img[y1:y2, x1:x2]
        fname = f"{label}_{counts[label]:03d}.png"
        path  = str(TEMP_BLOCKS / fname)
        cv2.imwrite(path, crop)
        result.append({**det, "bbox": [int(x1), int(y1), int(x2), int(y2)], "crop_path": path})
    return result


# ══════════════════════════════════════════════════════════════════
#  BLOCK 3 - Word/Text Region Detection
# ══════════════════════════════════════════════════════════════════

def detect_text_regions(crop_path: str):
    if HAS_CRAFT:
        return _detect_words_craft(crop_path)
    return _detect_words_cv(crop_path)


def _detect_words_craft(crop_path):
    import craft_text_detector as craft
    result  = craft.detect_text(crop_path)
    regions = []
    for box in result["boxes"]:
        xs = [p[0] for p in box]; ys = [p[1] for p in box]
        regions.append({"bbox": [int(min(xs)), int(min(ys)),
                                  int(max(xs)), int(max(ys))]})
    return regions


def _detect_words_cv(crop_path: str):
    img            = cv2.imread(crop_path)
    orig_h, orig_w = img.shape[:2]
    scale = 2
    up    = cv2.resize(img, (orig_w * scale, orig_h * scale),
                       interpolation=cv2.INTER_CUBIC)
    gray  = cv2.cvtColor(up, cv2.COLOR_BGR2GRAY)
    gray  = cv2.GaussianBlur(gray, (3, 3), 0)
    _, binary = cv2.threshold(gray, 0, 255,
                              cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    up_h, up_w = binary.shape
    row_sums   = binary.sum(axis=1).astype(np.float32)
    row_smooth = np.convolve(row_sums, np.ones(5) / 5, mode='same')
    in_line    = (row_smooth > up_w * 255 * 0.005).astype(np.int8)
    diff       = np.diff(in_line, prepend=0, append=0)
    starts     = np.where(diff == 1)[0]
    ends       = np.where(diff == -1)[0]
    line_bands = [(s, e) for s, e in zip(starts, ends) if e - s >= 4]
    MIN_GAP_PX = 6
    regions    = []
    for (ly, ly_end) in line_bands:
        line_h   = ly_end - ly
        line_bin = binary[ly:ly_end, :]
        col_sums = line_bin.sum(axis=0).astype(np.float32)
        has_ink  = (col_sums > line_h * 255 * 0.01).astype(np.int8)
        cdiff    = np.diff(has_ink, prepend=0, append=0)
        w_starts = np.where(cdiff == 1)[0]
        w_ends   = np.where(cdiff == -1)[0]
        if len(w_starts) == 0:
            continue
        y1 = max(0,      ly     // scale)
        y2 = min(orig_h, ly_end // scale)
        if y2 - y1 < 2:
            continue
        cur_x1 = int(w_starts[0])
        cur_x2 = int(w_ends[0])
        for i in range(1, len(w_starts)):
            gap = int(w_starts[i]) - cur_x2
            if gap < MIN_GAP_PX:
                cur_x2 = int(w_ends[i])
            else:
                x1 = max(0,      cur_x1 // scale)
                x2 = min(orig_w, cur_x2 // scale)
                if x2 - x1 >= 2:
                    regions.append({"bbox": [x1, y1, x2, y2]})
                cur_x1 = int(w_starts[i])
                cur_x2 = int(w_ends[i])
        x1 = max(0,      cur_x1 // scale)
        x2 = min(orig_w, cur_x2 // scale)
        if x2 - x1 >= 2:
            regions.append({"bbox": [x1, y1, x2, y2]})
    regions.sort(key=lambda r: (r["bbox"][1], r["bbox"][0]))
    return regions


# ══════════════════════════════════════════════════════════════════
#  DEBUG - Save annotated region images
# ══════════════════════════════════════════════════════════════════

def save_debug_regions(crop_path: str, regions: list, texts: list = None):
    img = cv2.imread(crop_path)
    if img is None:
        return
    scale  = max(1, 200 // max(img.shape[0], 1))
    canvas = cv2.resize(img, (img.shape[1] * scale, img.shape[0] * scale),
                        interpolation=cv2.INTER_NEAREST)
    for i, region in enumerate(regions):
        x1, y1, x2, y2 = [c * scale for c in region["bbox"]]
        colours = [(0,220,0),(0,160,255),(255,80,80),(200,0,200)]
        colour  = colours[i % len(colours)]
        cv2.rectangle(canvas, (x1, y1), (x2, y2), colour, max(1, scale))
        label = str(i)
        if texts and i < len(texts) and texts[i].strip():
            label = f"{i}:{texts[i].strip()[:20]}"
        font_scale = max(0.35, scale * 0.25)
        thickness  = max(1, scale // 2)
        (tw, th), bl = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX,
                                       font_scale, thickness)
        cv2.rectangle(canvas,
                      (x1, max(0, y1 - th - bl - 2)),
                      (x1 + tw + 2, y1), (20, 20, 20), -1)
        cv2.putText(canvas, label,
                    (x1 + 1, max(th, y1 - bl - 1)),
                    cv2.FONT_HERSHEY_SIMPLEX, font_scale,
                    (255, 255, 255), thickness, cv2.LINE_AA)
    stem   = Path(crop_path).stem
    suffix = "_labelled.png" if texts else "_regions.png"
    out    = str(DEBUG_REGIONS / (stem + suffix))
    cv2.imwrite(out, canvas)
    return out


# ══════════════════════════════════════════════════════════════════
#  BLOCK 4 - CRNN Model (matches trained weights exactly)
# ══════════════════════════════════════════════════════════════════

def _preprocess_for_crnn(img_bgr: np.ndarray, height: int = 32) -> np.ndarray:
    h, w = img_bgr.shape[:2]
    if h == 0 or w == 0:
        return np.zeros((1, height, 8), dtype=np.float32)
    new_w   = max(int(w * height / max(h, 1)), 8)
    resized = cv2.resize(img_bgr, (new_w, height), interpolation=cv2.INTER_CUBIC)
    gray    = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
    norm    = (gray.astype(np.float32) / 255.0 - 0.5) / 0.5
    return norm[np.newaxis, ...]   # [1, H, W]


def build_crnn_model():
    import torch.nn as nn

    class VGGFeatures(nn.Module):
        def __init__(self):
            super().__init__()
            def cb(ci, co, pool=True):
                l = [nn.Conv2d(ci, co, 3, padding=1),
                     nn.BatchNorm2d(co), nn.ReLU(inplace=True)]
                if pool: l.append(nn.MaxPool2d(2, 2))
                return nn.Sequential(*l)
            self.features = nn.Sequential(
                cb(1, 64), cb(64, 128), cb(128, 256, pool=False), cb(256, 256),
                cb(256, 512, pool=False), cb(512, 512), cb(512, 512, pool=False),
                nn.Conv2d(512, 512, (2, 1)), nn.BatchNorm2d(512), nn.ReLU(inplace=True),
            )
        def forward(self, x): return self.features(x)

    class ChannelAttention(nn.Module):
        def __init__(self, c, r=16):
            super().__init__()
            self.fc = nn.Sequential(
                nn.Linear(c, c//r), nn.ReLU(),
                nn.Linear(c//r, c), nn.Sigmoid()
            )
        def forward(self, x):
            return x * self.fc(x.mean(dim=[2,3])).unsqueeze(-1).unsqueeze(-1)

    class CRNN(nn.Module):
        def __init__(self, n):
            super().__init__()
            self.cnn       = VGGFeatures()
            self.attention = ChannelAttention(512)                 # matches weights
            self.rnn       = nn.ModuleList([nn.LSTM(512, 256,      # matches weights
                                bidirectional=True, batch_first=True)])
            self.rnn2      = nn.ModuleList([nn.LSTM(512, 256,      # matches weights
                                bidirectional=True, batch_first=True)])
            self.fc        = nn.Linear(512, n)

        def forward(self, x):
            f     = self.cnn(x)
            f     = self.attention(f).squeeze(2).permute(0, 2, 1)
            o1, _ = self.rnn[0](f)
            o2, _ = self.rnn2[0](o1)
            return self.fc(o2).permute(1, 0, 2)

    return CRNN(n=BLANK_IDX + 1)


def ctc_greedy_decode(log_probs: np.ndarray) -> str:
    pred  = np.argmax(log_probs, axis=-1)
    chars, prev = [], BLANK_IDX
    for p in pred:
        if p != prev and p != BLANK_IDX and p < len(VOCAB):
            chars.append(VOCAB[p])
        prev = p
    return "".join(chars)


class CRNNRecognizer:
    def __init__(self, model_path: str = None):
        self.model_path = model_path or str(MODELS_DIR / "crnn_weights.pth")
        self._model     = None

    def _load(self):
        if self._model is not None:
            return
        import torch
        model = build_crnn_model()
        if os.path.exists(self.model_path):
            raw = torch.load(self.model_path, map_location="cpu", weights_only=True)
            if isinstance(raw, dict) and "model_state_dict" in raw:
                state = raw["model_state_dict"]
            elif isinstance(raw, dict) and "state_dict" in raw:
                state = raw["state_dict"]
            else:
                state = raw
            missing, unexpected = model.load_state_dict(state, strict=False)
            if missing:
                print(f"[CRNN] Missing keys: {missing}")
            if unexpected:
                print(f"[CRNN] Unexpected keys: {unexpected}")
            if not missing and not unexpected:
                print(f"[CRNN] Weights loaded cleanly from {self.model_path}")
        else:
            print(f"[CRNN] WARNING: no weights at {self.model_path}")
        model.eval()
        self._model = model

    def recognize_batch(self, crops: list) -> list:
        if HAS_TORCH:
            return self._recognize_batch_direct(crops)
        return self._recognize_batch_subprocess(crops)

    def _recognize_batch_direct(self, crops: list) -> list:
        import torch
        self._load()
        results = []
        with torch.no_grad():
            for img_bgr in crops:
                if img_bgr is None or img_bgr.size == 0:
                    results.append("")
                    continue
                tensor = torch.tensor(_preprocess_for_crnn(img_bgr)).unsqueeze(0)
                logits = self._model(tensor)
                lp     = torch.log_softmax(logits, dim=-1)
                arr    = lp[:, 0, :].cpu().numpy()
                results.append(ctc_greedy_decode(arr))
        return results

    def _recognize_batch_subprocess(self, crops: list) -> list:
        tmp_dir    = tempfile.mkdtemp()
        crops_list = []
        try:
            for i, img in enumerate(crops):
                p = os.path.join(tmp_dir, f"crop_{i:04d}.png")
                if img is not None and img.size > 0:
                    cv2.imwrite(p, img)
                else:
                    cv2.imwrite(p, np.zeros((32, 8, 3), dtype=np.uint8))
                crops_list.append(p)
            crops_json = os.path.join(tmp_dir, "crops.json")
            out_json   = os.path.join(tmp_dir, "results.json")
            with open(crops_json, "w") as f:
                json.dump(crops_list, f)
            py     = _venv_python(VENV_TORCH)
            script = ROOT / "_crnn_worker.py"
            if not py.exists():
                return ["<torch-unavailable>"] * len(crops)
            result = subprocess.run(
                [str(py), str(script), crops_json, self.model_path, out_json],
                capture_output=True, text=True
            )
            if result.returncode != 0:
                print(f"[CRNN] worker stderr:\n{result.stderr}")
                return ["<error>"] * len(crops)
            with open(out_json) as f:
                raw = json.load(f)
            texts = [""] * len(crops)
            for item in raw:
                texts[item["index"]] = item["text"]
            return texts
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)


# ══════════════════════════════════════════════════════════════════
#  MAIN PIPELINE
# ══════════════════════════════════════════════════════════════════

def run_ocr_pipeline(
    image_path:      str,
    yolo_model_path: str,
    crnn_model_path: str   = None,
    yolo_conf:       float = 0.25,
    verbose:         bool  = True,
):
    t0  = time.time()
    log = print if verbose else lambda *a: None

    shutil.rmtree(TEMP_BLOCKS, ignore_errors=True)
    TEMP_BLOCKS.mkdir(parents=True)

    log(f"\n{'='*60}")
    log(f"  CV OCR Pipeline")
    log(f"  Image : {image_path}")
    log(f"  YOLO  : {yolo_model_path}")
    log(f"{'='*60}")

    # Step 1: Block detection
    log("\n[1/4] Detecting blocks with YOLOv8...")
    detections = detect_blocks_yolo(image_path, yolo_model_path, yolo_conf)
    log(f"      Found {len(detections)} blocks.")

    # Step 2: Crop & save
    log("\n[2/4] Cropping and saving blocks...")
    detections = crop_and_save_blocks(image_path, detections)
    log(f"      Saved to {TEMP_BLOCKS}/")

    # Step 3: Text region detection
    log("\n[3/4] Detecting text regions in each block...")
    method = "CRAFT" if HAS_CRAFT else "OpenCV-CC"
    log(f"      Method: {method}")
    for det in detections:
        regions = detect_text_regions(det["crop_path"])
        det["text_regions"] = regions
        save_debug_regions(det["crop_path"], regions)
        log(f"      {Path(det['crop_path']).name}: {len(regions)} word regions")

    # Step 4: CRNN recognition
    log("\n[4/4] Recognizing characters with CRNN...")
    crnn            = CRNNRecognizer(crnn_model_path)
    full_text_parts = []

    for det in detections:
        crop_img = cv2.imread(det["crop_path"])
        regions  = det["text_regions"]
        word_crops = []
        for region in regions:
            x1, y1, x2, y2 = region["bbox"]
            wc = crop_img[y1:y2, x1:x2] if crop_img is not None else None
            word_crops.append(wc)

        texts = crnn.recognize_batch(word_crops) if word_crops else []

        block_texts = []
        for region, text in zip(regions, texts):
            region["text"] = text
            if text.strip():
                block_texts.append(text.strip())

        save_debug_regions(det["crop_path"], regions, texts)

        block_full        = " ".join(block_texts)
        det["block_text"] = block_full
        full_text_parts.append(f"[{det['label']}]\n{block_full}")
        log(f"      {det['label']}: \"{block_full[:80]}\"")

    full_text = "\n\n".join(full_text_parts)

    # ── Extraction log ────────────────────────────────────────────
    lines      = [l.strip() for l in full_text.splitlines() if l.strip()]
    word_count = len(full_text.split())
    log(f"\n{'='*60}")
    log(f"  CV EXTRACTION RESULT")
    log(f"  Characters : {len(full_text):,}")
    log(f"  Words      : {word_count:,}")
    log(f"  Lines      : {len(lines):,}")
    log(f"{'='*60}")
    log("  -- TEXT PREVIEW (first 30 lines) --")
    for i, line in enumerate(lines[:30], 1):
        log(f"  {i:>3}| {line[:120]}")
    if len(lines) > 30:
        log(f"  ... ({len(lines)-30} more lines not shown) ...")
    section_kws = ["experience","education","skills","projects",
                   "summary","objective","certifications","achievements"]
    found = [kw for kw in section_kws if kw in full_text.lower()]
    if found:
        log(f"  Sections detected: {', '.join(found)}")
    else:
        log("  WARNING: No standard CV sections detected")
    log(f"{'='*60}\n")

    # Metadata
    metadata = {
        "image_path":  str(image_path),
        "yolo_model":  str(yolo_model_path),
        "crnn_model":  str(crnn_model_path or crnn.model_path),
        "timestamp":   time.strftime("%Y-%m-%d %H:%M:%S"),
        "elapsed_sec": round(time.time() - t0, 2),
        "word_method": method,
        "blocks":      detections,
        "full_text":   full_text,
    }
    with open(METADATA_FILE, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2, ensure_ascii=False, cls=NumpyEncoder)

    log(f"  Done in {metadata['elapsed_sec']}s")
    log(f"  Metadata      -> {METADATA_FILE}")
    log(f"  Debug regions -> {DEBUG_REGIONS}/")
    return metadata


# CLI
if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="CV OCR Pipeline")
    ap.add_argument("image",      help="Path to input CV image")
    ap.add_argument("yolo_model", help="Path to trained YOLOv8 .pt model")
    ap.add_argument("--crnn",     help="Path to CRNN weights (.pth)", default=None)
    ap.add_argument("--conf",     type=float, default=0.25)
    ap.add_argument("--quiet",    action="store_true")
    args = ap.parse_args()
    result = run_ocr_pipeline(
        image_path      = args.image,
        yolo_model_path = args.yolo_model,
        crnn_model_path = args.crnn,
        yolo_conf       = args.conf,
        verbose         = not args.quiet,
    )
    print("\n-- Extracted Text --")
    print(result["full_text"])