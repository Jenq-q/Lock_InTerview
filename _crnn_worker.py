"""
_crnn_worker.py
Runs inside venv_torch. Called ONCE PER BLOCK (not per word crop).
Loads the model a single time, then processes all crops in the block.

Usage:
    python _crnn_worker.py <crops_json> <model_weights> <output_json>

    crops_json  : path to a JSON file containing a list of image paths
    output_json : receives a list of {"index": i, "text": "..."} dicts
"""
import sys, json, os
import cv2
import numpy as np
import torch
import torch.nn as nn

crops_json_path, weights_path, out_path = sys.argv[1], sys.argv[2], sys.argv[3]

# ── Vocabulary ──────────────────────────────────────────────────────────────
VOCAB     = " !\"#$%&'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\]^_`abcdefghijklmnopqrstuvwxyz{|}~"
BLANK_IDX = len(VOCAB)

# ── Model (must match ocr_pipeline.py exactly) ──────────────────────────────
class VGGFeatures(nn.Module):
    def __init__(self):
        super().__init__()
        def cb(ci, co, pool=True):
            l = [nn.Conv2d(ci, co, 3, padding=1), nn.BatchNorm2d(co), nn.ReLU(inplace=True)]
            if pool: l.append(nn.MaxPool2d(2, 2))
            return nn.Sequential(*l)
        self.features = nn.Sequential(
            cb(1,  64), cb(64, 128), cb(128, 256, pool=False), cb(256, 256),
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
        att = self.fc(x.mean(dim=[2,3])).unsqueeze(-1).unsqueeze(-1)
        return x * att

class CRNN(nn.Module):
    def __init__(self, n):
        super().__init__()
        self.cnn  = VGGFeatures()
        self.att  = ChannelAttention(512)
        self.rnn1 = nn.LSTM(512, 256, bidirectional=True, batch_first=True)
        self.rnn2 = nn.LSTM(512, 256, bidirectional=True, batch_first=True)
        self.fc   = nn.Linear(512, n)
    def forward(self, x):
        f = self.cnn(x)
        f = self.att(f).squeeze(2).permute(0, 2, 1)
        o1, _ = self.rnn1(f)
        o2, _ = self.rnn2(o1)
        return self.fc(o2).permute(1, 0, 2)   # [T, B, C]


def preprocess(img_bgr: np.ndarray, target_h: int = 32) -> torch.Tensor:
    """
    Simple resize preprocessing — matches SynthText training exactly.
    Clean digital CV text does not need CLAHE or upscaling.
    Train and inference must use identical preprocessing.
    """
    h, w = img_bgr.shape[:2]
    if h == 0 or w == 0:
        return torch.zeros(1, 1, target_h, 8)
    new_w   = max(int(w * target_h / max(h, 1)), 8)
    resized = cv2.resize(img_bgr, (new_w, target_h), interpolation=cv2.INTER_CUBIC)
    gray    = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
    norm    = (gray.astype(np.float32) / 255.0 - 0.5) / 0.5
    return torch.tensor(norm).unsqueeze(0).unsqueeze(0)  # [1, 1, H, W]


def ctc_decode(log_probs: np.ndarray) -> str:
    pred  = np.argmax(log_probs, axis=-1)
    chars, prev = [], BLANK_IDX
    for p in pred:
        if p != prev and p != BLANK_IDX and p < len(VOCAB):
            chars.append(VOCAB[p])
        prev = p
    return "".join(chars)


# ── Load model ONCE ──────────────────────────────────────────────────────────
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
model  = CRNN(BLANK_IDX + 1).to(device)

if os.path.exists(weights_path):
    state = torch.load(weights_path, map_location=device)
    # Handle checkpoint dicts that wrap state_dict
    if isinstance(state, dict) and "model_state_dict" in state:
        state = state["model_state_dict"]
    elif isinstance(state, dict) and "state_dict" in state:
        state = state["state_dict"]
    model.load_state_dict(state)
else:
    print(f"[crnn_worker] WARNING: weights not found at {weights_path}", flush=True)

model.eval()

# ── Load crop list ────────────────────────────────────────────────────────────
with open(crops_json_path) as f:
    crop_paths = json.load(f)   # list of absolute image paths

# ── Infer all crops ───────────────────────────────────────────────────────────
results = []
with torch.no_grad():
    for idx, img_path in enumerate(crop_paths):
        img = cv2.imread(img_path)
        if img is None:
            results.append({"index": idx, "text": ""})
            continue

        tensor = preprocess(img).to(device)
        logits = model(tensor)                        # [T, 1, C]
        lp     = torch.log_softmax(logits, dim=-1)
        arr    = lp[:, 0, :].cpu().numpy()
        text   = ctc_decode(arr)
        results.append({"index": idx, "text": text})

with open(out_path, "w") as f:
    json.dump(results, f)