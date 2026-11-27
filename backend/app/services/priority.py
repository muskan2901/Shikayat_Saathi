"""Deterministic priority rules. Same input always gives the same priority.

Rules, first match wins:
1. Safety hazard (live/exposed wire, open manhole) in any category -> CRITICAL
2. Cyber fraud reported within 24 hours of the incident -> HIGH
   (incident time unknown -> HIGH, because the first hours matter most for freezing funds)
3. Cyber fraud reported later -> MEDIUM
4. Municipal or electricity -> MEDIUM
5. Consumer -> LOW
"""

import re
from datetime import datetime, timedelta

from app.domain import Category, Priority, as_utc, utcnow

CYBER_FRAUD_URGENT_WINDOW = timedelta(hours=24)

_HAZARD_PATTERNS = [
    # English
    r"\b(live|exposed|naked|hanging|dangling|fallen|broken)\s+(electric(al)?\s+)?wires?\b",
    r"\bopen\s+manholes?\b",
    r"\bmanholes?\s+(is\s+|are\s+|left\s+)?(open|uncovered)\b",
    r"\bwires?\s+(is\s+|are\s+)?(hanging|dangling|exposed|sparking|fallen|lying)\b",
    r"\belectric(al)?\s+shocks?\b",
    r"\bshocks?\s+from\s+(the\s+)?(pole|wire|meter|tap|railing)\b",
    # Hinglish
    r"\b(nanga|khula|toota|latakta|latka|gira)\s+(hua\s+)?(bijli\s+ka\s+)?taar\b",
    r"\b(bijli\s+ka\s+)?taar\s+(nanga|khula|toota|latak|gira)",
    r"\bkhula\s+(hua\s+)?(manhole|gutter|naala)\b",
    r"\b(manhole|gutter)\s+khula\b",
    r"\bcurrent\s+(lag|maar)",
    # Hindi (Devanagari). \b is unreliable with Devanagari, so no word boundaries.
    r"(नंगा|खुला|टूटा|लटकता|गिरा)\s*(हुआ\s*)?(बिजली\s*का\s*)?तार",
    r"खुला\s*(हुआ\s*)?(मैनहोल|गटर|नाला)",
    r"(मैनहोल|गटर)\s*खुला",
    r"करंट",
]
_HAZARD_RE = re.compile("|".join(f"(?:{p})" for p in _HAZARD_PATTERNS), re.IGNORECASE)


def is_safety_hazard(*texts: str | None) -> bool:
    joined = " ".join(t.replace("_", " ") for t in texts if t)
    return bool(_HAZARD_RE.search(joined))


def compute_priority(
    category: Category,
    description: str,
    subcategory: str | None = None,
    incident_at: datetime | None = None,
    reported_at: datetime | None = None,
) -> Priority:
    if is_safety_hazard(description, subcategory):
        return Priority.CRITICAL

    if category is Category.CYBER_FRAUD:
        if incident_at is None:
            return Priority.HIGH
        reported = as_utc(reported_at) if reported_at else utcnow()
        if reported - as_utc(incident_at) <= CYBER_FRAUD_URGENT_WINDOW:
            return Priority.HIGH
        return Priority.MEDIUM

    if category in (Category.MUNICIPAL, Category.ELECTRICITY):
        return Priority.MEDIUM

    return Priority.LOW
