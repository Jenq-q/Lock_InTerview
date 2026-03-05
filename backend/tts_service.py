"""
tts_service.py  —  Kokoro TTS backend
Replaces browser SpeechSynthesisUtterance with real neural TTS.

Setup (run once in venv_voice):
    pip install kokoro-onnx soundfile numpy

Model files download automatically on first request from HuggingFace (~80MB).
Alternatively pre-download:
    python -c "from kokoro_onnx import Kokoro; Kokoro('kokoro-v1.0.onnx', 'voices-v1.0.bin')"

Voices (set TTS_VOICE in .env):
    af_heart   — American female, warm         (default, best for interviewer)
    af_sky     — American female, bright
    af_bella   — American female, expressive
    am_adam    — American male, neutral
    am_michael — American male, deep
    bf_emma    — British female
    bm_george  — British male
"""

import io
import logging
import os
import re
from functools import lru_cache

import numpy as np
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/tts", tags=["TTS"])

TTS_VOICE  = os.getenv("TTS_VOICE",  "af_heart")
TTS_SPEED  = float(os.getenv("TTS_SPEED", "1.0"))
SAMPLE_RATE = 24000   # Kokoro outputs 24kHz


# ── Lazy singleton ────────────────────────────────────────────────
@lru_cache(maxsize=1)
def _get_kokoro():
    try:
        from kokoro_onnx import Kokoro
        model = Kokoro("kokoro-v1.0.onnx", "voices-v1.0.bin")
        logger.info("Kokoro TTS model loaded")
        return model
    except Exception as e:
        logger.error(f"Failed to load Kokoro: {e}")
        raise


def _sanitise(text: str) -> str:
    """Strip markdown and clean text for TTS."""
    text = re.sub(r"\*{1,2}([^*]+)\*{1,2}", r"\1", text)   # bold/italic
    text = re.sub(r"`[^`]+`", "", text)                      # inline code
    text = re.sub(r"#+\s*", "", text)                        # headers
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)    # links
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _audio_to_wav_bytes(samples: np.ndarray, sample_rate: int) -> bytes:
    """Convert numpy float32 array to WAV bytes."""
    import soundfile as sf
    buf = io.BytesIO()
    sf.write(buf, samples, sample_rate, format="WAV", subtype="PCM_16")
    buf.seek(0)
    return buf.read()


# ── Request/response models ───────────────────────────────────────
class TTSRequest(BaseModel):
    text:  str
    voice: str  = TTS_VOICE
    speed: float = TTS_SPEED


# ── Endpoints ─────────────────────────────────────────────────────
@router.post("/synthesize")
async def synthesize(req: TTSRequest):
    """
    Synthesize speech and return a WAV audio stream.
    Frontend fetches this and plays it via the Web Audio API.
    """
    text = _sanitise(req.text)
    if not text:
        raise HTTPException(status_code=400, detail="Text is empty after sanitisation.")
    if len(text) > 2000:
        raise HTTPException(status_code=400, detail="Text too long (max 2000 chars).")

    logger.info(f"TTS: voice={req.voice} speed={req.speed} chars={len(text)}")

    try:
        kokoro = _get_kokoro()
        samples, rate = kokoro.create(text, voice=req.voice, speed=req.speed, lang="en-us")
        wav_bytes = _audio_to_wav_bytes(samples, rate)
        logger.info(f"TTS: generated {len(wav_bytes):,} bytes of audio")
    except Exception as e:
        logger.error(f"TTS synthesis failed: {e}")
        raise HTTPException(status_code=500, detail=f"TTS synthesis failed: {e}")

    return StreamingResponse(
        io.BytesIO(wav_bytes),
        media_type="audio/wav",
        headers={"Content-Disposition": "inline; filename=speech.wav"},
    )


@router.get("/voices")
async def list_voices():
    return {
        "voices": [
            {"id": "af_heart",   "description": "American female, warm (recommended)"},
            {"id": "af_sky",     "description": "American female, bright"},
            {"id": "af_bella",   "description": "American female, expressive"},
            {"id": "am_adam",    "description": "American male, neutral"},
            {"id": "am_michael", "description": "American male, deep"},
            {"id": "bf_emma",    "description": "British female"},
            {"id": "bm_george",  "description": "British male"},
        ],
        "current": TTS_VOICE,
    }


@router.get("/health")
async def tts_health():
    try:
        _get_kokoro()
        return {"status": "ready", "engine": "kokoro-onnx", "voice": TTS_VOICE}
    except Exception as e:
        return {"status": "error", "detail": str(e)}