"""
STT Service - Speech-to-Text using faster-whisper
Decodes audio in-process using av (already installed with faster-whisper)
No ffmpeg subprocess needed — avoids Windows permission issues entirely.
"""

import os
import io
import logging
import tempfile
import numpy as np
from faster_whisper import WhisperModel
from fastapi import APIRouter, UploadFile, File, HTTPException
from pydantic import BaseModel

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

MODEL_SIZE = os.getenv("WHISPER_MODEL_SIZE", "base")
DEVICE     = os.getenv("WHISPER_DEVICE", "cpu")
COMPUTE    = os.getenv("WHISPER_COMPUTE_TYPE", "int8")

logger.info(f"Loading Whisper model '{MODEL_SIZE}' on {DEVICE} ({COMPUTE})...")
whisper_model = WhisperModel(MODEL_SIZE, device=DEVICE, compute_type=COMPUTE)
logger.info("Whisper model loaded.")

router = APIRouter(prefix="/stt", tags=["Speech-to-Text"])


class TranscriptionResult(BaseModel):
    text: str
    language: str
    confidence: float


def decode_audio_bytes(raw_bytes: bytes) -> np.ndarray:
    """
    Decode any audio format (webm, ogg, mp4, wav) from raw bytes
    into a 16kHz mono float32 numpy array — using PyAV which is
    already installed as a faster-whisper dependency.
    No subprocess, no ffmpeg binary needed.
    """
    import av

    audio_buf = io.BytesIO(raw_bytes)
    samples = []

    with av.open(audio_buf, mode="r", metadata_errors="ignore") as container:
        # Find the audio stream
        audio_stream = next(
            (s for s in container.streams if s.type == "audio"), None
        )
        if audio_stream is None:
            raise ValueError("No audio stream found in uploaded file")

        resampler = av.AudioResampler(
            format="fltp",       # float32 planar — what Whisper expects
            layout="mono",
            rate=16000,          # 16kHz
        )

        for frame in container.decode(audio_stream):
            resampled = resampler.resample(frame)
            for rf in resampled:
                arr = rf.to_ndarray()   # shape: (1, samples)
                samples.append(arr[0])  # take first (only) channel

        # Flush resampler
        for rf in resampler.resample(None):
            arr = rf.to_ndarray()
            samples.append(arr[0])

    if not samples:
        raise ValueError("No audio samples decoded — recording may be empty")

    audio = np.concatenate(samples).astype(np.float32)
    logger.info(f"Decoded audio: {len(audio)/16000:.2f}s at 16kHz")
    return audio


@router.post("/transcribe", response_model=TranscriptionResult)
async def transcribe_audio(audio: UploadFile = File(...)):
    # Validate MIME type — strip codec params e.g. "audio/webm;codecs=opus"
    allowed_types = {"audio/wav", "audio/mpeg", "audio/webm",
                     "audio/ogg", "audio/mp4", "audio/x-wav"}
    base_type = (audio.content_type or "").split(";")[0].strip()
    if base_type and base_type not in allowed_types:
        raise HTTPException(status_code=415,
            detail=f"Unsupported audio type: {audio.content_type}")

    raw_data = await audio.read()

    if len(raw_data) < 1000:
        raise HTTPException(status_code=400,
            detail="Audio too short — did the recording capture anything?")

    logger.info(f"Received audio: {base_type}, {len(raw_data):,} bytes")

    try:
        # Decode directly in-process — no temp files, no subprocess
        audio_array = decode_audio_bytes(raw_data)

        # Pass numpy array directly to Whisper (it accepts ndarray)
        segments, info = whisper_model.transcribe(
            audio_array,
            beam_size=1,
            language="en",
            vad_filter=True,
            vad_parameters=dict(min_silence_duration_ms=500),
        )
        segment_list = list(segments)
        full_text    = " ".join(s.text.strip() for s in segment_list)
        avg_conf     = (
            sum(s.avg_logprob for s in segment_list) / len(segment_list)
            if segment_list else 0.0
        )
        logger.info(f"Transcription done: '{full_text[:80]}'")
        return TranscriptionResult(
            text=full_text.strip(),
            language=info.language,
            confidence=round(float(avg_conf), 4),
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Transcription error: {e}")
        raise HTTPException(status_code=500,
            detail=f"Transcription failed: {str(e)}")