"""
question_generator.py
Question generation with three modes — matches the original pipeline exactly:
  - adapter : Qwen2.5-1.5B + LoRA adapter (best quality)
  - base    : Qwen2.5-1.5B base only
  - template: deterministic fallback, no model needed

Set env vars or .env:
  QGEN_MODE         = adapter | base | template   (default: template until model ready)
  QGEN_ADAPTER_PATH = path to LoRA adapter folder
  QGEN_BASE_MODEL   = HuggingFace model ID or local path
  QGEN_MAX_TOKENS   = max new tokens per generation (default: 220)
  V5_DATA_PATH      = path to v5.json dataset
"""

import json
import logging
import os
import random
import re
from pathlib import Path
from typing import List, Optional

logger = logging.getLogger(__name__)

# ── Config from env ───────────────────────────────────────────────
QGEN_MODE         = os.getenv("QGEN_MODE",         "template")
QGEN_ADAPTER_PATH = os.getenv("QGEN_ADAPTER_PATH", "assets/model_adapter")
QGEN_BASE_MODEL   = os.getenv("QGEN_BASE_MODEL",   "Qwen/Qwen2.5-1.5B-Instruct")
QGEN_MAX_TOKENS   = int(os.getenv("QGEN_MAX_TOKENS", "220"))
V5_DATA_PATH      = os.getenv("V5_DATA_PATH",      "assets/v5.json")

DEFAULT_TOPICS = [
    "system design","api design","database indexing","caching",
    "concurrency","testing strategy","observability","microservices tradeoffs",
]

CONTENT_STOPWORDS = {
    "the","a","an","and","or","to","of","in","on","for","with","by","as","at",
    "is","are","was","were","be","been","it","this","that","these","those","you",
    "your","we","our","they","their","from","can","could","should","would","will",
    "may","might","if","when","then","than","into","about","using","used","use",
}


# ── Shared utils ──────────────────────────────────────────────────
def _normalize(text: str) -> str:
    v = (text or "").lower()
    v = re.sub(r"[^a-z0-9\s]", " ", v)
    return re.sub(r"\s+", " ", v).strip()


def _stem_token(token: str) -> str:
    for suffix in ("ingly","edly","ing","ed","ly","tion","ions","es","s"):
        if len(token) > 5 and token.endswith(suffix):
            return token[:-len(suffix)]
    return token


def _content_tokens(text: str) -> List[str]:
    return [
        _stem_token(t) for t in _normalize(text).split()
        if len(t) > 2 and t not in CONTENT_STOPWORDS
    ]


def _extract_key_terms(answer: str, limit: int=8) -> List[str]:
    from collections import Counter
    counts = Counter(_content_tokens(answer))
    return [t for t,_ in counts.most_common() if not t.isdigit() and len(t)>=4][:limit]


def _normalize_generated_terms(raw, fallback_answer: str) -> List[str]:
    if isinstance(raw, list):
        values = [str(v) for v in raw]
    elif isinstance(raw, str):
        values = [v.strip() for v in raw.split(",") if v.strip()]
    else:
        values = []
    seen, terms = set(), []
    for value in values:
        n = re.sub(r"[^a-z0-9\s+#-]", " ", value.lower())
        n = re.sub(r"\s+", " ", n).strip()
        if len(n) >= 3 and n not in seen:
            seen.add(n); terms.append(n)
            if len(terms) >= 8: break
    return terms or _extract_key_terms(fallback_answer)


def _difficulty_to_tier(difficulty: str) -> str:
    v = difficulty.strip().lower()
    if v == "junior": return "easy"
    if v == "senior": return "hard"
    return "medium"


def _build_topic_schedule(topics: List[str], n: int, seed: int) -> List[str]:
    pool = list(topics) if topics else list(DEFAULT_TOPICS)
    rng  = random.Random(seed)
    rng.shuffle(pool)
    return [pool[i % len(pool)] for i in range(max(1, n))]


# ── Dataset mode ──────────────────────────────────────────────────
def _load_v5_dataset() -> List[dict]:
    path = Path(V5_DATA_PATH)
    if not path.exists():
        logger.warning(f"v5.json not found at {V5_DATA_PATH}")
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    logger.info(f"Loaded {len(data)} rows from v5.json")
    return data


def _pick_from_dataset(
    topics: List[str],
    difficulty: str,
    n: int,
    seed: int,
) -> List[dict]:
    data = _load_v5_dataset()
    if not data:
        return []

    tier_map = {"junior":"easy","mid":"medium","senior":"hard"}
    tier     = tier_map.get(difficulty, "medium")
    filtered = [r for r in data if str(r.get("tier","")).lower() == tier]
    if not filtered:
        filtered = data

    # Try to match topics
    topic_set = {t.lower() for t in topics}
    preferred = [
        r for r in filtered
        if any(t in str(r.get("subject","")).lower() or
               t in str(r.get("subfield","")).lower()
               for t in topic_set)
    ]
    pool = preferred if len(preferred) >= n else filtered
    rng  = random.Random(seed)
    selected = rng.sample(pool, min(n, len(pool)))

    out = []
    for r in selected:
        out.append({
            "question":  str(r.get("question","")),
            "answer":    str(r.get("answer","")),
            "key_terms": _extract_key_terms(str(r.get("answer",""))),
            "subject":   str(r.get("subject", r.get("subfield","general"))),
            "tier":      str(r.get("tier","")),
            "source":    "dataset-v5",
        })
    return out


# ── Template mode ─────────────────────────────────────────────────
def _template_question(topic: str, role: str, difficulty: str) -> dict:
    """Deterministic fallback — ported directly from interview_assessment.py"""
    focus = topic.strip() or "software engineering fundamentals"
    tier  = _difficulty_to_tier(difficulty)
    rl    = f"{difficulty} {role}".strip()
    fl    = focus.lower()

    if "api" in fl:
        q = f"As a {rl}, how would you design a robust API for high traffic and safe backward compatibility?"
        a = ("A strong answer should cover clear API contracts, versioning strategy, idempotency, "
             "rate limiting, and reliable error handling. It should explain tradeoffs, testing approach, "
             "and production monitoring for latency and failure patterns.")
        terms = ["api contract","versioning","idempotency","rate limiting","error handling","testing","monitoring"]
    elif "sql" in fl or "index" in fl or "database" in fl:
        q = f"As a {rl}, how would you diagnose and optimize a slow database query in production?"
        a = ("A strong answer should explain reading query plans, identifying bottlenecks, "
             "adding selective indexes, and validating improvements with realistic workloads. "
             "It should mention tradeoffs for write performance, storage cost, and rollback safety.")
        terms = ["query plan","indexing","bottleneck","latency","tradeoffs","workload","rollback"]
    elif "cache" in fl:
        q = f"As a {rl}, how would you implement caching for read-heavy endpoints and keep data consistent?"
        a = ("A strong answer should describe a cache strategy such as cache-aside, TTL choices, "
             "invalidation on updates, and safeguards against stale data. It should include hit-rate monitoring "
             "and fallback behavior during cache failures.")
        terms = ["cache-aside","ttl","invalidation","stale data","hit rate","fallback","consistency"]
    elif "concurrency" in fl:
        q = f"As a {rl}, how would you handle concurrency issues in a shared-state backend service?"
        a = ("A strong answer should discuss race conditions, locking or transactional boundaries, "
             "idempotency for retries, and failure-safe update flows.")
        terms = ["race condition","locking","transaction","idempotency","retries","testing","contention"]
    elif "test" in fl:
        q = f"As a {rl}, how would you design a practical testing strategy for a backend service?"
        a = ("A strong answer should separate unit, integration, and end-to-end tests, define what each "
             "layer validates, and describe CI gating rules.")
        terms = ["unit test","integration test","end-to-end","ci","mocking","flaky tests","coverage"]
    elif any(w in fl for w in ["docker","kubernetes","ci/cd","observability"]):
        q = f"As a {rl}, how would you ship and operate a {focus} workload with safe deployment and observability?"
        a = ("A strong answer should explain containerization, deployment pipeline checks, rollback strategy, "
             "and service health signals. It should include metrics, logs, traces, and alerting thresholds.")
        terms = ["containerization","deployment","rollback","metrics","logs","traces","alerting"]
    elif "system design" in fl:
        q = f"As a {rl}, how would you design a scalable backend system with clear service boundaries and high availability?"
        a = ("A strong answer should define workload requirements, component boundaries, data consistency approach, "
             "and failure isolation strategy.")
        terms = ["service boundaries","availability","consistency","tradeoffs","scaling","failure isolation","monitoring"]
    elif any(w in fl for w in ["python","django","fastapi"]):
        fw = "Django service" if "django" in fl else ("FastAPI service" if "fastapi" in fl else "Python backend")
        q = f"As a {rl}, how would you structure a {fw} for maintainability, testing, and performance?"
        a = ("A strong answer should cover modular architecture, request validation, database access patterns, "
             "and performance bottleneck handling.")
        terms = ["architecture","validation","database","performance","testing","error handling","diagnostics"]
    else:
        q = f"As a {rl}, how would you design {focus} with clear tradeoffs for reliability and scalability?"
        a = (f"A strong answer should define requirements for {focus}, explain a practical architecture, "
             "and justify tradeoffs around performance, correctness, and operational support.")
        terms = [focus,"tradeoffs","scalability","reliability","testing","monitoring","failure handling"]

    return {
        "question":  q,
        "answer":    a,
        "key_terms": _normalize_generated_terms(terms, a),
        "subject":   focus,
        "tier":      tier,
        "source":    "generated-template",
    }


def _generate_template_questions(
    n: int, seed: int, role: str, difficulty: str, topics: List[str]
) -> List[dict]:
    schedule = _build_topic_schedule(topics, n, seed)
    return [_template_question(t, role, difficulty) for t in schedule[:n]]


# ── Model mode ────────────────────────────────────────────────────
def _extract_json_payload(text: str) -> Optional[dict]:
    v = (text or "").strip()
    v = re.sub(r"^```(?:json)?\s*", "", v, flags=re.IGNORECASE).strip()
    v = re.sub(r"\s*```$", "", v).strip()
    for candidate in [v, v[v.find("{"):v.rfind("}")+1] if "{" in v else ""]:
        try:
            p = json.loads(candidate)
            if isinstance(p, dict): return p
        except Exception:
            continue
    return None


def _normalize_generated_row(payload: dict, topic: str, difficulty: str) -> Optional[dict]:
    q = str(payload.get("question","")).strip()
    a = str(payload.get("answer","")).strip()
    if len(q) < 10 or len(a) < 16: return None
    return {
        "question":  q,
        "answer":    a,
        "key_terms": _normalize_generated_terms(payload.get("key_terms",[]), a),
        "subject":   str(payload.get("subject", topic)).strip() or topic,
        "tier":      _difficulty_to_tier(difficulty),
        "source":    "generated-model",
    }


def _load_model_and_tokenizer(mode: str):
    """Load Qwen model + optional LoRA adapter. Cached after first call."""
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    adapter_path = Path(QGEN_ADAPTER_PATH)
    base_model_id = QGEN_BASE_MODEL

    if mode == "adapter":
        if not adapter_path.exists():
            raise FileNotFoundError(f"Adapter not found: {adapter_path}. Use QGEN_MODE=template until ready.")
        cfg_path = adapter_path / "adapter_config.json"
        if cfg_path.exists():
            cfg = json.loads(cfg_path.read_text())
            base_model_id = cfg.get("base_model_name_or_path", base_model_id)
        tokenizer_source = str(adapter_path)
    else:
        tokenizer_source = base_model_id

    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype  = torch.float16 if device == "cuda" else torch.float32

    tokenizer = AutoTokenizer.from_pretrained(tokenizer_source, use_fast=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    base = AutoModelForCausalLM.from_pretrained(base_model_id, torch_dtype=dtype).to(device)

    if mode == "adapter":
        from peft import PeftModel
        model = PeftModel.from_pretrained(base, str(adapter_path))
    else:
        model = base

    model.eval()
    logger.info(f"Model loaded: {base_model_id} | mode={mode} | device={device}")
    return model, tokenizer, device


_MODEL_CACHE = {}

def _get_model(mode: str):
    if mode not in _MODEL_CACHE:
        _MODEL_CACHE[mode] = _load_model_and_tokenizer(mode)
    return _MODEL_CACHE[mode]


def _decode_once(model, tokenizer, device, prompt: str, do_sample=True,
                 temperature=0.7, top_p=0.9, top_k=40) -> str:
    import torch
    inputs = tokenizer(prompt, return_tensors="pt").to(device)
    kw = {
        "max_new_tokens": QGEN_MAX_TOKENS,
        "pad_token_id":   tokenizer.eos_token_id,
        "do_sample":      do_sample,
        "temperature":    temperature if do_sample else 1.0,
        "top_p":          top_p       if do_sample else 1.0,
        "top_k":          top_k       if do_sample else 50,
    }
    with torch.no_grad():
        out = model.generate(**inputs, **kw)
    text = tokenizer.decode(out[0], skip_special_tokens=True)
    return text[len(prompt):].strip() if text.startswith(prompt) else text.strip()


def _generate_with_model(
    n: int, seed: int, role: str, difficulty: str, topics: List[str], mode: str
) -> List[dict]:
    model, tokenizer, device = _get_model(mode)
    schedule    = _build_topic_schedule(topics, n, seed)
    generated   = []
    seen        = set()

    for i in range(n):
        topic  = schedule[i]
        prompt = (
            "You are building a software engineering interview assessment.\n"
            "Return ONLY valid JSON with keys: question, answer, key_terms, subject, source, tier.\n"
            "Rules:\n"
            "- question: one interview question under 45 words.\n"
            "- answer: high-quality expected answer in 2 to 4 sentences.\n"
            "- key_terms: list of 5 to 8 short technical terms.\n"
            "- subject: short topic label.\n"
            "- source: generated-model.\n"
            "- tier: easy, medium, or hard.\n\n"
            f"Role: {role}\nDifficulty: {difficulty}\nTopic: {topic}\n"
        )
        row = None
        for profile in [
            {"do_sample":True,  "temperature":0.7, "top_p":0.9, "top_k":40},
            {"do_sample":True,  "temperature":0.55,"top_p":0.92,"top_k":30},
            {"do_sample":False, "temperature":1.0, "top_p":1.0, "top_k":50},
        ]:
            text    = _decode_once(model, tokenizer, device, prompt, **profile)
            payload = _extract_json_payload(text)
            if payload is None: continue
            row = _normalize_generated_row(payload, topic, difficulty)
            if row is None: continue
            key = _normalize(row["question"])
            if key in seen: row = None; continue
            seen.add(key); break

        if row is None:
            logger.warning(f"Model generation failed for topic '{topic}', using template.")
            row = _template_question(topic, role, difficulty)

        generated.append(row)

    return generated


# ── Public entry point ────────────────────────────────────────────
def generate_questions(
    topics:     List[str],
    difficulty: str,
    role:       str,
    n:          int  = 7,
    seed:       int  = 42,
    mode:       str  = None,
) -> List[dict]:
    """
    Generate n interview questions.

    mode override priority: argument > QGEN_MODE env var
    Modes:
      "template" - fast, no model, deterministic
      "dataset"  - sample from v5.json (requires V5_DATA_PATH)
      "adapter"  - Qwen + LoRA (requires QGEN_ADAPTER_PATH)
      "base"     - Qwen base only
    """
    mode = mode or QGEN_MODE
    logger.info(f"Generating {n} questions | mode={mode} | difficulty={difficulty} | role={role}")

    if mode == "dataset":
        questions = _pick_from_dataset(topics, difficulty, n, seed)
        if len(questions) >= n:
            return questions
        logger.warning(f"Dataset only returned {len(questions)}/{n}, filling with templates.")
        remaining = n - len(questions)
        questions += _generate_template_questions(remaining, seed+1, role, difficulty, topics)
        return questions[:n]

    if mode == "template":
        return _generate_template_questions(n, seed, role, difficulty, topics)

    # adapter or base — model inference
    try:
        return _generate_with_model(n, seed, role, difficulty, topics, mode)
    except Exception as e:
        logger.error(f"Model generation failed ({e}), falling back to template.")
        return _generate_template_questions(n, seed, role, difficulty, topics)