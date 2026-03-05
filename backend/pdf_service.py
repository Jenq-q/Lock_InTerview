"""
pdf_service.py
Extracts structured text from a CV PDF using pdfplumber (primary)
with PyPDF2 as fallback.
"""

import io
import logging

logger = logging.getLogger(__name__)


def extract_text_from_pdf(file_bytes: bytes) -> str:
    """
    Try pdfplumber first (handles tables + layout well),
    fall back to PyPDF2 if not installed or fails.
    """
    # ── pdfplumber ────────────────────────────────────────────────
    try:
        import pdfplumber
        text_parts = []
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            for page in pdf.pages:
                t = page.extract_text()
                if t:
                    text_parts.append(t)
        text = "\n".join(text_parts).strip()
        if text:
            logger.info(f"pdfplumber extracted {len(text)} chars from PDF")
            return text
        logger.warning("pdfplumber returned empty text, trying PyPDF2")
    except ImportError:
        logger.warning("pdfplumber not installed, trying PyPDF2")
    except Exception as e:
        logger.warning(f"pdfplumber failed: {e}, trying PyPDF2")

    # ── PyPDF2 fallback ───────────────────────────────────────────
    try:
        import PyPDF2
        reader = PyPDF2.PdfReader(io.BytesIO(file_bytes))
        text   = "\n".join(
            page.extract_text() or "" for page in reader.pages
        ).strip()
        logger.info(f"PyPDF2 extracted {len(text)} chars from PDF")
        return text
    except Exception as e:
        raise RuntimeError(f"PDF extraction failed: {e}")