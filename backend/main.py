"""
main.py  v3.0
Full pipeline: CV -> OCR/PDF -> CV analysis -> Question gen -> TTS -> STT -> Feedback
"""

import logging
import tempfile
import wave
import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)s  %(message)s")
log = logging.getLogger(__name__)

from dotenv import load_dotenv
load_dotenv()

from stt_service      import router as stt_router,  whisper_model
from tts_service      import router as tts_router
from cv_service       import router as cv_router
from question_service import router as question_router
from feedback_service import router as feedback_router

app = FastAPI(
    title        = "Lock-Interview API",
    description  = "CV-aware AI interview platform",
    version      = "3.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins     = ["*"],
    allow_credentials = True,
    allow_methods     = ["*"],
    allow_headers     = ["*"],
)

app.include_router(stt_router)
app.include_router(tts_router)
app.include_router(cv_router)
app.include_router(question_router)
app.include_router(feedback_router)


@app.on_event("startup")
async def warmup_whisper():
    log.info("Warming up Whisper model...")
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            tmp_path = f.name
        with wave.open(tmp_path, "w") as wf:
            wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(16000)
            wf.writeframes(b"\x00\x00" * 16000)
        list(whisper_model.transcribe(tmp_path, beam_size=1, language="en")[0])
        log.info("Whisper warmed up and ready")
    except Exception as e:
        log.warning(f"Whisper warmup failed (non-fatal): {e}")
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)

    # Log question generation mode
    mode = os.getenv("QGEN_MODE", "template")
    log.info(f"Question generation mode: {mode}")
    if mode == "dataset":
        v5 = os.getenv("V5_DATA_PATH", "assets/v5.json")
        log.info(f"  v5.json: {v5} ({'found' if os.path.exists(v5) else 'NOT FOUND'})")
    elif mode in ("adapter","base"):
        ap = os.getenv("QGEN_ADAPTER_PATH", "assets/model_adapter")
        log.info(f"  Adapter: {ap} ({'found' if os.path.exists(ap) else 'NOT FOUND'})")


@app.get("/health")
async def health():
    return {"status": "ok", "version": "3.0.0"}


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)