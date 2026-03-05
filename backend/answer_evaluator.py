"""
answer_evaluator.py
Direct port of _evaluate_answer() and all helpers from interview_assessment.py.
No changes to scoring logic — identical results to the original CLI pipeline.
"""

import re
from collections import Counter
from typing import Dict, List, Optional

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

# ── Constants ─────────────────────────────────────────────────────
SEMANTIC_ALIASES = {
    "k8s": "kubernetes", "postgres": "postgresql", "js": "javascript",
    "ci cd": "ci/cd", "ci-cd": "ci/cd", "ml": "machine learning",
    "oop": "object oriented programming", "authn": "authentication",
    "authz": "authorization", "dto": "data transfer object",
}

QUALITY_HINTS = {
    "depth": {
        "tradeoff","latency","throughput","consistency","availability",
        "scalability","reliability","fault","failure","index","cache","bottleneck",
    },
    "practicality": {
        "example","implemented","production","monitoring","alert","metric",
        "deploy","rollback","test","incident","aws","docker","kubernetes",
        "postgresql",
    },
    "structure": {
        "first","second","finally","because","therefore","however",
        "for example","in practice","tradeoff",
    },
}

GENERIC_ANSWER_PHRASES = {
    "best practices","depends on the use case","it depends",
    "i would optimize performance","use efficient algorithms","write clean code",
    "follow standards","use good architecture","improve scalability and reliability",
}

CONTENT_STOPWORDS = {
    "the","a","an","and","or","to","of","in","on","for","with","by","as","at",
    "is","are","was","were","be","been","it","this","that","these","those","you",
    "your","we","our","they","their","from","can","could","should","would","will",
    "may","might","if","when","then","than","into","about","using","used","use",
}


# ── Helpers ───────────────────────────────────────────────────────
def _normalize(text: str) -> str:
    v = (text or "").lower()
    v = re.sub(r"[^a-z0-9\s]", " ", v)
    return re.sub(r"\s+", " ", v).strip()


def _tokens(text: str) -> List[str]:
    return _normalize(text).split() if text else []


def _stem_token(token: str) -> str:
    for suffix in ("ingly","edly","ing","ed","ly","tion","ions","es","s"):
        if len(token) > 5 and token.endswith(suffix):
            return token[:-len(suffix)]
    return token


def _content_tokens(text: str) -> List[str]:
    return [
        _stem_token(t) for t in _tokens(text)
        if len(t) > 2 and t not in CONTENT_STOPWORDS
    ]


def _bounded(v: float, lo=0.0, hi=1.0) -> float:
    return max(lo, min(hi, v))


def _semantic_canonicalize(text: str) -> str:
    n = _normalize(text)
    for raw, canonical in SEMANTIC_ALIASES.items():
        n = re.sub(rf"(?<![a-z0-9]){re.escape(raw)}(?![a-z0-9])", canonical, n)
    return n


def _semantic_similarity(prediction: str, reference: str) -> float:
    pred = _semantic_canonicalize(prediction)
    ref  = _semantic_canonicalize(reference)
    if not pred.strip() or not ref.strip():
        return 0.0
    try:
        wv  = TfidfVectorizer(ngram_range=(1,2))
        wm  = wv.fit_transform([pred, ref])
        wcos = float(cosine_similarity(wm[0:1], wm[1:2])[0][0])
        cv  = TfidfVectorizer(analyzer="char_wb", ngram_range=(3,5))
        cm  = cv.fit_transform([pred, ref])
        ccos = float(cosine_similarity(cm[0:1], cm[1:2])[0][0])
        lex  = _token_f1(pred, ref)
        pc   = set(_content_tokens(pred))
        rc   = set(_content_tokens(ref))
        co   = len(pc&rc)/len(pc|rc) if pc and rc else 0.0
        return _bounded(0.40*wcos + 0.25*ccos + 0.20*lex + 0.15*co)
    except Exception:
        return _token_f1(pred, ref)


def _token_f1(prediction: str, reference: str) -> float:
    pt = _tokens(prediction); rt = _tokens(reference)
    if not pt or not rt: return 0.0
    common  = Counter(pt) & Counter(rt)
    overlap = sum(common.values())
    if not overlap: return 0.0
    p = overlap/len(pt); r = overlap/len(rt)
    return 2*p*r/(p+r)


def _clarity_score(text: str) -> float:
    words = _tokens(text)
    if not words: return 0.0
    n = len(words)
    length_score  = 1.0 if 20<=n<=220 else (n/20 if n<20 else max(0.0,220/n))
    sents         = max(1, len([s for s in re.split(r"[.!?]+", text) if s.strip()]))
    sentence_score= min(sents,4)/4.0
    unique_ratio  = len(set(words))/max(1,n)
    rep_score     = min(1.0, unique_ratio/0.65)
    complete      = float(text.strip().endswith((".",  "!", "?")))
    return 0.35*length_score + 0.20*sentence_score + 0.30*rep_score + 0.15*complete


def _unsupported_token_rate(prediction: str, question: str, reference: str) -> float:
    pt = _content_tokens(prediction)
    if not pt: return 0.0
    support = set(_content_tokens(question+" "+reference))
    if not support: return 1.0
    return sum(1 for t in pt if t not in support)/len(pt)


def _extract_key_terms(reference: str, limit: int=8) -> List[str]:
    counts = Counter(_content_tokens(reference))
    terms = []
    for token,_ in counts.most_common():
        if not token.isdigit() and len(token)>=4:
            terms.append(token)
            if len(terms)>=limit: break
    return terms


def _rubric_terms(reference: str, rubric: Optional[List[str]], limit: int=8) -> List[str]:
    if rubric:
        seen, out = set(), []
        for term in rubric:
            for t in _content_tokens(str(term)):
                if t not in seen:
                    seen.add(t); out.append(t)
                    if len(out)>=limit: return out
        if out: return out
    return _extract_key_terms(reference, limit)


def _quality_subscores(candidate: str, sem_sim: float, coverage: float, unsupported: float) -> Dict:
    words   = _tokens(candidate)
    content = _content_tokens(candidate)
    lower   = candidate.lower()
    sents   = max(1, len([s for s in re.split(r"[.!?]+", candidate) if s.strip()]))

    sh = sum(1 for h in QUALITY_HINTS["structure"] if h in lower)
    structure = _bounded(0.50*min(1.0,sents/4) + 0.35*min(1.0,sh/3) + 0.15*float(candidate.strip().endswith((".",  "!", "?"))))

    dh    = sum(1 for t in content if t in QUALITY_HINTS["depth"])
    var   = len(set(content))/max(1,len(content))
    depth = _bounded(0.60*min(1.0,len(content)/28) + 0.20*var + 0.20*min(1.0,dh/3))

    ph          = sum(1 for t in content if t in QUALITY_HINTS["practicality"])
    practicality= _bounded(0.65*min(1.0,ph/3) + 0.35*float("example" in lower or "for instance" in lower or "in production" in lower))

    n = len(words)
    conciseness = 1.0 if 30<=n<=130 else (_bounded(n/30) if n<30 else _bounded(130/n))

    correctness = _bounded(0.55*sem_sim + 0.35*coverage + 0.10*(1-unsupported))

    return {
        "structure":    round(structure,4),
        "depth":        round(depth,4),
        "practicality": round(practicality,4),
        "conciseness":  round(conciseness,4),
        "correctness":  round(correctness,4),
    }


def _generic_penalty(candidate, question, key_terms, coverage, sem_sim, depth) -> float:
    lower = (candidate or "").lower()
    hits  = sum(1 for p in GENERIC_ANSWER_PHRASES if p in lower)
    if hits == 0: return 0.0
    ct = set(_content_tokens(candidate))
    ft = set(_content_tokens(question)) | {str(t).lower() for t in key_terms}
    overlap = len(ct&ft)/max(1,len(ct)) if ct else 0.0
    pen = 0.0
    if overlap  < 0.25: pen += 0.10
    if coverage < 0.30: pen += 0.08
    if sem_sim  < 0.30: pen += 0.06
    if depth    < 0.40: pen += 0.04
    pen += min(0.10, 0.03*hits)
    return round(_bounded(pen, 0.0, 0.28), 4)


def _grade_label(score: float) -> str:
    if score >= 85: return "Excellent"
    if score >= 70: return "Good"
    if score >= 50: return "Average"
    if score >= 30: return "Weak"
    return "Poor"


# ── Main public function ───────────────────────────────────────────
def evaluate_answer(
    question:     str,
    reference:    str,
    candidate:    str,
    rubric_terms: Optional[List[str]] = None,
) -> dict:
    """
    Identical scoring logic to interview_assessment._evaluate_answer().
    Returns a dict with score, grade, feedback, and all sub-metrics.
    """
    key_terms = _rubric_terms(reference, rubric_terms)
    candidate = (candidate or "").strip()

    if not candidate:
        empty_q = {"structure":0.0,"depth":0.0,"practicality":0.0,"conciseness":0.0,"correctness":0.0}
        return {
            "score":0.0,"grade":"Poor","pass":False,
            "f1":0.0,"semantic_similarity":0.0,"coverage":0.0,
            "clarity":0.0,"unsupported_rate":0.0,
            "quality_subscores":empty_q,"quality_score":0.0,
            "alignment":"Weak","hallucination_risk":"Low",
            "rubric_terms":key_terms,"matched_terms":[],"missing_terms":key_terms,
            "feedback":"No answer provided. Add a concise technical explanation with key concepts.",
        }

    f1         = _token_f1(candidate, reference)
    sem_sim    = _semantic_similarity(candidate, reference)
    unsupported= _unsupported_token_rate(candidate, question, reference)
    clarity    = _clarity_score(candidate)

    cand_terms    = set(_content_tokens(candidate))
    matched_terms = [t for t in key_terms if t in cand_terms]
    missing_terms = [t for t in key_terms if t not in cand_terms]
    coverage      = len(matched_terms)/len(key_terms) if key_terms else 0.0

    qs = _quality_subscores(candidate, sem_sim, coverage, unsupported)
    quality_score = (
        0.20*qs["structure"] + 0.25*qs["depth"] + 0.20*qs["practicality"] +
        0.15*qs["conciseness"] + 0.20*qs["correctness"]
    )
    generic_pen = _generic_penalty(candidate, question, key_terms, coverage, sem_sim, qs["depth"])

    raw   = 100.0*(0.30*sem_sim + 0.20*f1 + 0.30*coverage + 0.15*quality_score + 0.05*(1-unsupported))
    score = max(0.0, min(100.0, raw*(1-generic_pen)))
    grade = _grade_label(score)
    passed= score >= 60.0 and not (coverage < 0.28 and sem_sim < 0.30)

    alignment = (
        "Strong"   if sem_sim>=0.60 or f1>=0.45 or coverage>=0.65 else
        "Moderate" if sem_sim>=0.38 or f1>=0.25 or coverage>=0.40 else
        "Weak"
    )
    risk = "Low" if unsupported<=0.20 else ("Medium" if unsupported<=0.45 else "High")

    words = len(candidate.split())
    fb = []
    fb.append("Good technical foundation." if passed else "Answer needs improvement.")
    if sem_sim   < 0.40: fb.append("Answer drifts from the expected technical direction.")
    if coverage  < 0.45 and missing_terms: fb.append(f"Missing key concepts: {', '.join(missing_terms[:4])}.")
    if qs["depth"]        < 0.45: fb.append("Add deeper reasoning and explicit tradeoffs.")
    if qs["practicality"] < 0.35: fb.append("Include a concrete implementation or production example.")
    if unsupported > 0.45: fb.append("Too many unsupported claims; stay anchored to core concepts.")
    if generic_pen >= 0.10: fb.append("Answer is too generic; tie it to the exact technologies in the question.")
    if words < 10:  fb.append("Add more technical detail.")
    elif words > 180: fb.append("Be more concise.")

    return {
        "score":              round(score, 2),
        "grade":              grade,
        "pass":               passed,
        "f1":                 round(f1, 4),
        "semantic_similarity":round(sem_sim, 4),
        "coverage":           round(coverage, 4),
        "clarity":            round(clarity, 4),
        "unsupported_rate":   round(unsupported, 4),
        "quality_subscores":  qs,
        "quality_score":      round(quality_score, 4),
        "alignment":          alignment,
        "hallucination_risk": risk,
        "rubric_terms":       key_terms,
        "matched_terms":      matched_terms,
        "missing_terms":      missing_terms,
        "feedback":           " ".join(fb).strip(),
    }