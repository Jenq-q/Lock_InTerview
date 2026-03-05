"""
_crnn_worker.py
Model definition matches the trained weights exactly:
  self.attention  (not self.att)
  self.rnn        nn.ModuleList  (not self.rnn1)
  self.rnn2       nn.ModuleList  (not self.rnn2 plain LSTM)
"""
import sys, json, os
import cv2
import numpy as np
import torch
import torch.nn as nn

crops_json_path, weights_path, out_path = sys.argv[1], sys.argv[2], sys.argv[3]

VOCAB     = " !\"#$%&'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\]^_`abcdefghijklmnopqrstuvwxyz{|}~"
BLANK_IDX = len(VOCAB)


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
        return x * self.fc(x.mean(dim=[2,3])).unsqueeze(-1).unsqueeze(-1)


class CRNN(nn.Module):
    def __init__(self, n):
        super().__init__()
        self.cnn       = VGGFeatures()
        self.attention = ChannelAttention(512)                              # matches weights
        self.rnn       = nn.ModuleList([nn.LSTM(512, 256,                  # matches weights
                            bidirectional=True, batch_first=True)])
        self.rnn2      = nn.ModuleList([nn.LSTM(512, 256,                  # matches weights
                            bidirectional=True, batch_first=True)])
        self.fc        = nn.Linear(512, n)

    def forward(self, x):
        f      = self.cnn(x)
        f      = self.attention(f).squeeze(2).permute(0, 2, 1)
        o1, _  = self.rnn[0](f)
        o2, _  = self.rnn2[0](o1)
        return self.fc(o2).permute(1, 0, 2)


def preprocess(img_bgr: np.ndarray, target_h: int = 32) -> torch.Tensor:
    h, w = img_bgr.shape[:2]
    if h == 0 or w == 0:
        return torch.zeros(1, 1, target_h, 32)  # 32 not 8
    new_w   = max(int(w * target_h / max(h, 1)), 32)  # minimum 32px wide
    resized = cv2.resize(img_bgr, (new_w, target_h), interpolation=cv2.INTER_CUBIC)
    gray    = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
    norm    = (gray.astype(np.float32) / 255.0 - 0.5) / 0.5
    return torch.tensor(norm).unsqueeze(0).unsqueeze(0)


def ctc_decode(log_probs: np.ndarray) -> str:
    pred = np.argmax(log_probs, axis=-1)
    chars, prev = [], BLANK_IDX
    for p in pred:
        if p != prev and p != BLANK_IDX and p < len(VOCAB):
            chars.append(VOCAB[p])
        prev = p
    return "".join(chars)


# ── Load model ONCE ───────────────────────────────────────────────
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
model  = CRNN(BLANK_IDX + 1).to(device)

if os.path.exists(weights_path):
    raw = torch.load(weights_path, map_location=device, weights_only=True)
    if isinstance(raw, dict) and "model_state_dict" in raw:
        state = raw["model_state_dict"]
    elif isinstance(raw, dict) and "state_dict" in raw:
        state = raw["state_dict"]
    else:
        state = raw

    missing, unexpected = model.load_state_dict(state, strict=False)
    if missing:
        print(f"[crnn_worker] Missing keys: {missing}", flush=True)
    if unexpected:
        print(f"[crnn_worker] Unexpected keys: {unexpected}", flush=True)
    if not missing and not unexpected:
        print(f"[crnn_worker] Weights loaded cleanly.", flush=True)
else:
    print(f"[crnn_worker] WARNING: weights not found at {weights_path}", flush=True)

model.eval()

# ── Run inference ─────────────────────────────────────────────────
with open(crops_json_path) as f:
    crop_paths = json.load(f)

results = []
with torch.no_grad():
    for idx, img_path in enumerate(crop_paths):
        img = cv2.imread(img_path)
        if img is None:
            results.append({"index": idx, "text": ""})
            continue
        tensor = preprocess(img).to(device)
        logits = model(tensor)
        lp     = torch.log_softmax(logits, dim=-1)
        arr    = lp[:, 0, :].cpu().numpy()
        results.append({"index": idx, "text": ctc_decode(arr)})

with open(out_path, "w") as f:
    json.dump(results, f)