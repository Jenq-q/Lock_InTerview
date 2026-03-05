"""
feedback_service.py
FastAPI router for per-answer feedback and session scorecard.
Uses the same scoring logic as the original CLI pipeline.

POST /feedback/answer   → score one answer
POST /feedback/session  → full scorecard for all answers
"""

import logging
from collections import defaultdict
from typing import List, Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/feedback", tags=["Feedback & Scoring"])


# ── Models ────────────────────────────────────────────────────────
class AnswerSubmission(BaseModel):
    question_id:    int
    question_text:  str
    reference:      str        # reference answer from /questions/generate
    candidate:      str        # transcribed user answer from STT
    subject:        str = ""
    tier:           str = ""
    rubric_terms:   Optional[List[str]] = None


class AnswerFeedback(BaseModel):
    question_id:          int
    question_text:        str
    candidate_answer:     str
    score:                float
    grade:                str
    passed:               bool
    feedback:             str
    alignment:            str
    hallucination_risk:   str
    semantic_similarity:  float
    coverage:             float
    missing_terms:        List[str]
    quality_score:        float


class SessionSubmission(BaseModel):
    answers: List[AnswerSubmission]
    cv_skills:  List[str] = []
    cv_role:    str        = "software engineer"
    cv_topics:  List[str] = []


class WeightedSkillScore(BaseModel):
    skill:         str
    weight:        float
    average_score: float


class SessionScorecard(BaseModel):
    overall_score:          float
    overall_grade:          str
    interview_readiness:    str
    pass_rate:              float
    semantic_score:         float
    concept_coverage_score: float
    quality_score:          float
    clarity_score:          float
    grounding_score:        float
    weighted_overall_score: float
    weighted_skill_scores:  List[WeightedSkillScore]
    strength_areas:         List[str]
    improvement_areas:      List[str]
    priority_actions:       List[str]
    per_question:           List[dict]


# ── Single answer endpoint ─────────────────────────────────────────
@router.post("/answer", response_model=AnswerFeedback)
async def score_answer(submission: AnswerSubmission):
    if not submission.candidate.strip():
        raise HTTPException(status_code=400, detail="Candidate answer is empty")
    if not submission.reference.strip():
        raise HTTPException(status_code=400, detail="Reference answer is required")

    from answer_evaluator import evaluate_answer

    result = evaluate_answer(
        question     = submission.question_text,
        reference    = submission.reference,
        candidate    = submission.candidate,
        rubric_terms = submission.rubric_terms,
    )

    logger.info(
        f"Q{submission.question_id}: score={result['score']} "
        f"grade={result['grade']} alignment={result['alignment']}"
    )

    return AnswerFeedback(
        question_id         = submission.question_id,
        question_text       = submission.question_text,
        candidate_answer    = submission.candidate,
        score               = result["score"],
        grade               = result["grade"],
        passed              = result["pass"],
        feedback            = result["feedback"],
        alignment           = result["alignment"],
        hallucination_risk  = result["hallucination_risk"],
        semantic_similarity = result["semantic_similarity"],
        coverage            = result["coverage"],
        missing_terms       = result["missing_terms"],
        quality_score       = result["quality_score"],
    )


# ── Session scorecard endpoint ─────────────────────────────────────
@router.post("/session", response_model=SessionScorecard)
async def session_scorecard(submission: SessionSubmission):
    if not submission.answers:
        raise HTTPException(status_code=400, detail="No answers provided")

    from answer_evaluator import evaluate_answer, _grade_label

    # Score every answer
    results = []
    for ans in submission.answers:
        ev = evaluate_answer(
            question     = ans.question_text,
            reference    = ans.reference,
            candidate    = ans.candidate,
            rubric_terms = ans.rubric_terms,
        )
        results.append({
            "question_id":   ans.question_id,
            "question_text": ans.question_text,
            "subject":       ans.subject or "general",
            "candidate":     ans.candidate,
            **ev,
        })

    scorecard = _build_scorecard(
        results = results,
        skills  = submission.cv_skills,
        role    = submission.cv_role,
        topics  = submission.cv_topics,
    )

    logger.info(
        f"Session complete: overall={scorecard['overall_score']} "
        f"readiness={scorecard['interview_readiness']}"
    )
    return SessionScorecard(**scorecard)


# ── Scorecard builder — ported from cv_interview_pipeline.py ──────
def _avg(values: List[float]) -> float:
    return sum(values)/len(values) if values else 0.0


def _subject_weight(subject: str, skills: List[str], role: str, topics: List[str]) -> float:
    n = (subject or "general").strip().lower()
    w = 1.0
    if n in {s.lower() for s in skills}:  w += 0.45
    if n in {t.lower() for t in topics}:  w += 0.35
    if n in role.lower():                  w += 0.20
    return w


def _build_scorecard(
    results: List[dict],
    skills:  List[str],
    role:    str,
    topics:  List[str],
) -> dict:
    from answer_evaluator import _grade_label

    scores     = [float(r["score"])               for r in results]
    sem_scores = [float(r["semantic_similarity"])  for r in results]
    cov_scores = [float(r["coverage"])             for r in results]
    qs_scores  = [float(r["quality_score"])        for r in results]
    cl_scores  = [float(r["clarity"])              for r in results]
    un_scores  = [float(r["unsupported_rate"])     for r in results]

    # Subject breakdown
    by_subject = defaultdict(list)
    from collections import Counter
    missing_terms = Counter()
    for r in results:
        subj = str(r.get("subject","general")).strip().lower()
        by_subject[subj].append(float(r["score"]))
        missing_terms.update([str(t).lower() for t in r.get("missing_terms",[])])

    subject_avg = sorted(
        [(k, _avg(v)) for k,v in by_subject.items()],
        key=lambda x: x[1], reverse=True
    )
    strengths    = [s for s,sc in subject_avg if sc>=60][:3] or [s for s,_ in subject_avg[:2]]
    improvements = [s for s,sc in reversed(subject_avg) if sc<60][:3] or [s for s,_ in subject_avg[-2:]]

    # Weighted skill scores
    weight_sum, weighted_total = 0.0, 0.0
    weighted_rows = []
    for subj, avg_score in subject_avg:
        w = _subject_weight(subj, skills, role, topics)
        weight_sum     += w
        weighted_total += avg_score * w
        weighted_rows.append({"skill":subj,"weight":round(w,2),"average_score":round(avg_score,2)})
    weighted_rows.sort(key=lambda r: r["average_score"], reverse=True)
    w_overall = (weighted_total/weight_sum) if weight_sum > 0 else 0.0

    # Priority actions
    actions = []
    if _avg(sem_scores)*100 < 55: actions.append("Improve semantic alignment: answer the exact question before adding extra details.")
    if _avg(cov_scores)*100 < 55: actions.append("Improve concept coverage by including core technical terms asked in each question.")
    if _avg(qs_scores)*100  < 55: actions.append("Improve quality: add structure, practical examples, and trade-off reasoning.")
    if _avg(cl_scores)*100  < 55: actions.append("Improve answer structure: define the concept, explain trade-offs, then give a practical example.")
    if _avg(un_scores)*100  > 45: actions.append("Reduce unsupported claims and stay anchored to concrete implementation details.")
    for skill in improvements: actions.append(f"Practice {skill} with role-focused mock interview questions.")
    for term,_ in missing_terms.most_common(3): actions.append(f"Revise the concept '{term}' and include it explicitly when relevant.")
    seen_actions, deduped = set(), []
    for a in actions:
        if a not in seen_actions: seen_actions.add(a); deduped.append(a)

    overall    = _avg(scores)
    effective  = _avg([overall, w_overall])
    readiness  = "Not Ready"
    if effective >= 80: readiness = "Interview Ready"
    elif effective >= 65: readiness = "Almost Ready"

    return {
        "overall_score":          round(overall, 2),
        "overall_grade":          _grade_label(effective),
        "interview_readiness":    readiness,
        "pass_rate":              round(100*sum(1 for r in results if r.get("pass"))/max(1,len(results)),2),
        "semantic_score":         round(_avg(sem_scores)*100, 2),
        "concept_coverage_score": round(_avg(cov_scores)*100, 2),
        "quality_score":          round(_avg(qs_scores)*100, 2),
        "clarity_score":          round(_avg(cl_scores)*100, 2),
        "grounding_score":        round(max(0.0, 100-_avg(un_scores)*100), 2),
        "weighted_overall_score": round(w_overall, 2),
        "weighted_skill_scores":  weighted_rows,
        "strength_areas":         strengths,
        "improvement_areas":      improvements,
        "priority_actions":       deduped[:7],
        "per_question":           results,
    }