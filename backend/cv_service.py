"""
cv_service.py
Unified CV processing endpoint.

Flow:
  POST /cv/process  (multipart file upload)
    ├─ PDF  → pdf_service.extract_text_from_pdf()
    └─ Image → ocr_pipeline.run_ocr_pipeline()
                 ├─ YOLOv8 block detection
                 ├─ OpenCV word region detection
                 └─ CRNN (VGG+Att+BiLSTM+CTC) character recognition
"""

import os
import logging
import tempfile
from pathlib import Path
from fastapi import APIRouter, UploadFile, File, HTTPException
from pydantic import BaseModel

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/cv", tags=["CV Processing"])

# ── Paths (adjust if your project layout differs) ─────────────────
# Assumes cv_service.py lives alongside ocr_pipeline.py in backend/
ROOT            = Path(__file__).parent
YOLO_MODEL_PATH = os.getenv("YOLO_MODEL_PATH", str(ROOT / "models" / "best.pt"))
CRNN_MODEL_PATH = os.getenv("CRNN_MODEL_PATH", str(ROOT / "models" / "crnn_weights.pth"))
YOLO_CONF       = float(os.getenv("YOLO_CONF", "0.25"))


# ── Response model ────────────────────────────────────────────────
class CVProcessResult(BaseModel):
    text:       str
    source:     str    # "pdf" | "ocr" | "ocr_fallback"
    char_count: int
    file_type:  str


# ── Helpers ───────────────────────────────────────────────────────
ALLOWED_TYPES = {
    "application/pdf",
    "image/jpeg", "image/jpg", "image/png", "image/webp",
}


def _process_pdf(raw: bytes) -> tuple[str, str]:
    """Returns (extracted_text, source_label)"""
    from pdf_service import extract_text_from_pdf
    text = extract_text_from_pdf(raw)
    return text, "pdf"


def _process_image(raw: bytes, filename: str) -> tuple[str, str]:
    """
    Saves the image to a temp file, runs the full OCR pipeline,
    returns (full_text, source_label).
    """
    # Determine extension from filename or default to .jpg
    ext = Path(filename or "cv.jpg").suffix.lower() or ".jpg"
    if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
        ext = ".jpg"

    # Write to temp file — ocr_pipeline.run_ocr_pipeline() needs a path
    with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
        tmp.write(raw)
        tmp_path = tmp.name

    try:
        yolo_ready = os.path.exists(YOLO_MODEL_PATH)
        crnn_ready = os.path.exists(CRNN_MODEL_PATH)

        if yolo_ready:
            # ── Full pipeline: YOLOv8 + word detection + CRNN ────────────
            logger.info(f"Running OCR pipeline on {tmp_path}")
            logger.info(f"  YOLO : {YOLO_MODEL_PATH}")
            logger.info(f"  CRNN : {CRNN_MODEL_PATH} ({'found' if crnn_ready else 'missing — will use random weights'})")

            from ocr_pipeline import run_ocr_pipeline
            metadata = run_ocr_pipeline(
                image_path      = tmp_path,
                yolo_model_path = YOLO_MODEL_PATH,
                crnn_model_path = CRNN_MODEL_PATH if crnn_ready else None,
                yolo_conf       = YOLO_CONF,
                verbose         = True,
            )
            text   = metadata.get("full_text", "").strip()
            source = "ocr"

        else:
            # ── Fallback: Tesseract (no YOLO model yet) ───────────────────
            logger.warning(
                f"YOLOv8 model not found at {YOLO_MODEL_PATH}. "
                "Falling back to Tesseract OCR."
            )
            text   = _tesseract_fallback(tmp_path)
            source = "ocr_fallback"

        return text, source

    finally:
        try:
            os.unlink(tmp_path)
        except Exception:
            pass


def _tesseract_fallback(image_path: str) -> str:
    """
    Simple Tesseract pass — used when YOLOv8 model isn't available yet.
    Install: pip install pytesseract  +  tesseract binary on PATH.
    """
    try:
        import pytesseract
        import cv2
        img    = cv2.imread(image_path)
        gray   = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        _, th  = cv2.threshold(gray, 0, 255,
                               cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        return pytesseract.image_to_string(th, config="--psm 6").strip()
    except Exception as e:
        logger.error(f"Tesseract fallback failed: {e}")
        return ""


# ── CV extraction logger ─────────────────────────────────────────
def _log_extracted_text(text: str, source: str):
    """Logs a structured preview of extracted CV text."""
    lines      = [l.strip() for l in text.splitlines() if l.strip()]
    word_count = len(text.split())
    char_count = len(text)

    logger.info("=" * 60)
    logger.info(f"  CV EXTRACTION RESULT  [{source.upper()}]")
    logger.info(f"  Characters : {char_count:,}")
    logger.info(f"  Words      : {word_count:,}")
    logger.info(f"  Lines      : {len(lines):,}")
    logger.info("=" * 60)

    # Print first 30 lines as preview
    preview_lines = lines[:30]
    logger.info("  -- TEXT PREVIEW (first 30 lines) --")
    for i, line in enumerate(preview_lines, 1):
        logger.info(f"  {i:>3}| {line[:120]}")
    if len(lines) > 30:
        logger.info(f"  ... ({len(lines) - 30} more lines) ...")
    logger.info("=" * 60)

    # Log section keywords found (useful to verify CV was parsed correctly)
    section_keywords = [
        "experience", "education", "skills", "projects",
        "summary", "objective", "certifications", "languages",
        "achievements", "publications", "references",
    ]
    found = [kw for kw in section_keywords if kw in text.lower()]
    if found:
        logger.info(f"  CV sections detected: {', '.join(found)}")
    else:
        logger.info("  WARNING: No standard CV sections detected — check extraction quality")
    logger.info("=" * 60)


# ── Endpoint ──────────────────────────────────────────────────────────
@router.post("/process", response_model=CVProcessResult)
async def process_cv(file: UploadFile = File(...)):
    """
    Accepts a CV file upload (PDF or image).
    - PDF  → pdfplumber / PyPDF2 text extraction
    - Image → YOLOv8 block detection + CRNN OCR pipeline
    Returns the extracted text for RAG + question generation.
    """
    base_type = (file.content_type or "").split(";")[0].strip().lower()

    if base_type not in ALLOWED_TYPES:
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported file type: {file.content_type}. "
                   f"Upload a PDF or image (JPG, PNG, WEBP)."
        )

    raw = await file.read()
    if len(raw) < 100:
        raise HTTPException(status_code=400, detail="File appears to be empty.")

    logger.info(
        f"CV received: {file.filename!r} | "
        f"type={base_type} | size={len(raw):,} bytes"
    )

    try:
        if base_type == "application/pdf":
            text, source = _process_pdf(raw)
        else:
            text, source = _process_image(raw, file.filename or "cv.jpg")
    except Exception as e:
        logger.error(f"CV processing error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

    if not text.strip():
        raise HTTPException(
            status_code=422,
            detail="Could not extract any text from the CV. "
                   "Try a cleaner scan or a PDF version."
        )

    logger.info(
        f"CV processed: {len(text)} chars via {source} | "
        f"file={file.filename!r}"
    )
    _log_extracted_text(text, source)

    return CVProcessResult(
        text       = text,
        source     = source,
        char_count = len(text),
        file_type  = base_type,
    )