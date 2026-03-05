"""
cv_analysis.py
Extracts structured signals from CV text:
skills, years of experience, difficulty, role, topics.
Ported directly from cv_interview_pipeline.py
"""

import re
from typing import Dict, List, Optional

DIFFICULTY_ORDER = ["junior", "mid", "senior"]

SKILL_CATALOG: Dict[str, List[str]] = {
    "python":          ["python"],
    "django":          ["django"],
    "flask":           ["flask"],
    "fastapi":         ["fastapi"],
    "sql":             ["sql", "postgres", "postgresql", "mysql", "sqlite"],
    "nosql":           ["mongodb", "mongo", "cassandra", "dynamodb", "redis"],
    "api design":      ["rest", "graphql", "api design", "openapi", "swagger"],
    "system design":   ["system design", "scalability", "distributed systems", "high availability"],
    "testing":         ["pytest", "unittest", "integration test", "unit test", "tdd", "testing"],
    "docker":          ["docker", "containerization", "containers"],
    "kubernetes":      ["kubernetes", "k8s"],
    "cloud":           ["aws", "gcp", "azure", "cloud"],
    "ci/cd":           ["ci/cd", "ci cd", "github actions", "jenkins", "gitlab ci"],
    "data engineering":["airflow", "spark", "etl", "data pipeline", "dbt"],
    "machine learning":["machine learning", "ml", "pytorch", "tensorflow", "scikit-learn"],
    "javascript":      ["javascript", "typescript", "node.js", "nodejs", "react"],
}

ROLE_HINTS = [
    "python developer", "backend engineer", "software engineer",
    "data engineer", "data scientist", "machine learning engineer",
    "devops engineer", "full stack engineer",
]

ROLE_TOPIC_MAP = {
    "backend":         ["api design", "database indexing", "caching", "concurrency"],
    "data":            ["sql", "data modeling", "data pipeline design"],
    "machine learning":["model evaluation", "feature engineering", "ml deployment"],
    "ml":              ["model evaluation", "feature engineering", "ml deployment"],
    "devops":          ["docker", "kubernetes", "ci/cd", "observability"],
    "full stack":      ["api design", "system design", "frontend integration"],
}


def extract_years_of_experience(cv_text: str) -> Optional[int]:
    text = cv_text.lower()
    for pattern in [
        r"(\d{1,2})\+?\s*(?:years|yrs)\s+(?:of\s+)?experience",
        r"experience\s*[:\-]?\s*(\d{1,2})\+?\s*(?:years|yrs)",
    ]:
        m = re.search(pattern, text)
        if m:
            y = int(m.group(1))
            if 0 <= y <= 45:
                return y

    ranges = re.findall(r"(20\d{2})\s*(?:-|–|to)\s*(20\d{2}|present|current|now)", text)
    from datetime import datetime
    cur = datetime.now().year
    durations = []
    for start, end in ranges:
        s = int(start)
        e = cur if end in {"present", "current", "now"} else int(end)
        if s <= e and s >= 1990:
            durations.append(e - s)
    if durations:
        return max(0, min(45, max(durations)))
    return None


def detect_skills(cv_text: str) -> List[str]:
    text = cv_text.lower()
    found = []
    for canonical, aliases in SKILL_CATALOG.items():
        for alias in aliases:
            pattern = rf"(?<![a-z0-9]){re.escape(alias.lower())}(?![a-z0-9])"
            if re.search(pattern, text):
                found.append(canonical)
                break
    return found


def infer_role(cv_text: str) -> str:
    text = cv_text.lower()
    for role in ROLE_HINTS:
        if role in text:
            return role
    if "python" in text:
        return "python backend engineer"
    return "software engineer"


def infer_difficulty(years: Optional[int]) -> str:
    if years is None:   return "mid"
    if years <= 2:      return "junior"
    if years <= 6:      return "mid"
    return "senior"


def build_topics(skills: List[str], role: str, max_topics: int = 10) -> List[str]:
    role_topics = []
    for key, topics in ROLE_TOPIC_MAP.items():
        if key in role.lower():
            role_topics.extend(topics)

    merged, seen = [], set()
    for topic in skills + role_topics:
        t = topic.strip().lower()
        if t and t not in seen:
            seen.add(t)
            merged.append(t)
        if len(merged) >= max_topics:
            break
    return merged or ["system design", "api design", "testing strategy"]


def extract_cv_keywords(cv_text: str, limit: int = 12) -> List[str]:
    from collections import Counter
    stop = {"with","from","that","this","have","will","your","team","years",
            "year","experience","working","using","engineer","developer"}
    words = re.findall(r"[a-zA-Z][a-zA-Z0-9+#\-/]{2,}", cv_text.lower())
    filtered = [w for w in words if w not in stop]
    return [t for t, _ in Counter(filtered).most_common(limit)]


def analyse_cv(cv_text: str) -> dict:
    """Main entry — returns all signals needed by question generation."""
    years      = extract_years_of_experience(cv_text)
    skills     = detect_skills(cv_text)
    role       = infer_role(cv_text)
    difficulty = infer_difficulty(years)
    topics     = build_topics(skills, role)
    keywords   = extract_cv_keywords(cv_text)

    return {
        "role":             role,
        "years_experience": years,
        "difficulty":       difficulty,
        "skills":           skills,
        "topics":           topics,
        "cv_keywords":      keywords,
    }