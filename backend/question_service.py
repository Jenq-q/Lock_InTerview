"""
question_service.py
FastAPI router — replaces the old placeholder question_service.py.

POST /questions/generate  → generates questions from CV text
POST /questions/status    → shows which mode is active
"""

import logging
from typing import List
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/questions", tags=["Question Generation"])


# ── Models ────────────────────────────────────────────────────────
class GenerateRequest(BaseModel):
    cv_text:       str
    num_questions: int = 7
    seed:          int = 42


class GeneratedQuestion(BaseModel):
    id:       int
    text:     str
    answer:   str           # reference answer (used by feedback endpoint)
    tier:     str
    subject:  str
    source:   str


class GenerateResponse(BaseModel):
    questions:  List[GeneratedQuestion]
    cv_profile: dict
    source:     str


# ── Endpoint ──────────────────────────────────────────────────────
@router.post("/generate", response_model=GenerateResponse)
async def generate_questions(req: GenerateRequest):
    if not req.cv_text.strip():
        raise HTTPException(status_code=400, detail="CV text is empty")
    if not 3 <= req.num_questions <= 15:
        raise HTTPException(status_code=400, detail="num_questions must be 3-15")

    from cv_analysis        import analyse_cv
    from question_generator import generate_questions as gen_q

    # 1. Extract CV signals
    profile = analyse_cv(req.cv_text)
    logger.info(
        f"CV profile: role={profile['role']} | difficulty={profile['difficulty']} | "
        f"skills={profile['skills'][:5]} | topics={profile['topics'][:5]}"
    )

    # 2. Generate questions
    raw = gen_q(
        topics     = profile["topics"],
        difficulty = profile["difficulty"],
        role       = profile["role"],
        n          = req.num_questions,
        seed       = req.seed,
    )

    questions = [
        GeneratedQuestion(
            id      = i + 1,
            text    = q["question"],
            answer  = q["answer"],      # kept for feedback scoring
            tier    = q.get("tier",""),
            subject = q.get("subject",""),
            source  = q.get("source",""),
        )
        for i, q in enumerate(raw)
    ]

    source = raw[0].get("source","unknown") if raw else "unknown"
    return GenerateResponse(questions=questions, cv_profile=profile, source=source)


# ── Status endpoint ───────────────────────────────────────────────
@router.get("/status")
async def generation_status():
    import os
    from pathlib import Path
    mode         = os.getenv("QGEN_MODE", "template")
    adapter_path = os.getenv("QGEN_ADAPTER_PATH", "assets/model_adapter")
    v5_path      = os.getenv("V5_DATA_PATH", "assets/v5.json")
    adapter_ready= Path(adapter_path).exists()
    v5_ready     = Path(v5_path).exists()

    return {
        "mode":          mode,
        "adapter_ready": adapter_ready,
        "adapter_path":  adapter_path,
        "v5_ready":      v5_ready,
        "v5_path":       v5_path,
        "note": (
            "Set QGEN_MODE=dataset to use v5.json. "
            "Set QGEN_MODE=adapter and QGEN_ADAPTER_PATH to use the Qwen+LoRA model."
        ),
    }