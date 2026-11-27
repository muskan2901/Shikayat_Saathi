"""Human-readable summaries (citizen's language) and the complaint payload (English, for admins)."""

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.ai.parsers import format_inr
from app.domain import IST, Category, Language
from app.engine import fields as F
from app.engine.i18n import EN, UNIT_WORDS, has, t
from app.schemas import ComplaintCreate

MAX_DESCRIPTION = 2000


@dataclass(frozen=True)
class SummaryItem:
    field: str
    label: str
    value: str


def category_label(category: Category, lang: Language) -> str:
    return t(f"cat.{category.value}", lang)


def field_label(name: str, lang: Language) -> str:
    return t(f"label.{name}", lang)


def display_value(name: str, value: Any, lang: Language) -> str:
    if value is None:
        return t("not_provided", lang)
    if isinstance(value, int) and name == "amount":
        return format_inr(value)
    if isinstance(value, dict) and "iso" in value:
        when = datetime.fromisoformat(value["iso"]).astimezone(IST)
        day = f"{when.day} {when:%b %Y}"
        if value.get("precision") == "datetime":
            return f"{day}, {when.hour % 12 or 12}:{when:%M} {when:%p}"
        return day
    if isinstance(value, str):
        if has(f"choice.{name}.{value}"):
            return t(f"choice.{name}.{value}", lang)
        if name == "duration":
            return _display_duration(value, lang)
    return str(value)


def _display_duration(value: str, lang: Language) -> str:
    if value == "today":
        return t("since_today", lang)
    m = re.fullmatch(r"(\d+(?:\.\d+)?) (hour|day|week|month|year)s?", value)
    if not m:
        return value
    n, unit = m.group(1), m.group(2)
    singular, plural = UNIT_WORDS[unit][lang]
    return f"{n} {singular if n == '1' else plural}"


def summary_items(category: Category, data: dict[str, Any], skipped: list[str], lang: Language) -> list[SummaryItem]:
    items = [SummaryItem("category", field_label("category", lang), category_label(category, lang).capitalize())]
    for s in F.relevant_specs(category, data):
        if s.name in data or s.name in skipped:
            items.append(SummaryItem(s.name, field_label(s.name, lang), display_value(s.name, data.get(s.name), lang)))
    return items


def summary_text(items: list[SummaryItem], lang: Language) -> str:
    lines = [t("summary_intro", lang), ""]
    lines += [f"{i.label}: {i.value}" for i in items]
    return "\n".join(lines)


def short_summary(category: Category, data: dict[str, Any], lang: Language) -> str:
    """One line for the ticket card, e.g. "Streetlight not working, Vijay Nagar, Indore, 1 month"."""
    parts = []
    for s in F.relevant_specs(category, data):
        if s.name in data and s.name not in ("consumer_number", "transaction_ref"):
            parts.append(display_value(s.name, data[s.name], lang))
        if len(parts) == 3:
            break
    return ", ".join(parts)


_WARD_RE = re.compile(r"(?i)\bward\s*(?:no\.?|number|#)?\s*[-:]?\s*(\d+[a-z]?)\b")


def build_complaint(
    category: Category,
    data: dict[str, Any],
    *,
    description: str,
    notes: list[str],
    language: Language,
    citizen_name: str | None,
) -> ComplaintCreate:
    """Map collected fields onto the existing ComplaintCreate schema (labels in English for admins)."""
    details = [
        f"- {field_label(s.name, EN)}: {display_value(s.name, data.get(s.name), EN)}"
        for s in F.relevant_specs(category, data)
    ]
    body = [description.strip() or "(No free-text description)", "", "Details collected by Shikayat Saathi (simulated intake):", *details]
    if notes:
        body += ["", "Safety notes from citizen:", *[f"- {n}" for n in notes]]
    text = "\n".join(body)
    if len(text) > MAX_DESCRIPTION:
        text = text[: MAX_DESCRIPTION - 1] + "…"

    sub_field = {Category.MUNICIPAL: "issue_type", Category.ELECTRICITY: "issue_type",
                 Category.CYBER_FRAUD: "fraud_type", Category.CONSUMER: "problem"}[category]
    sub_spec = F.spec(category, sub_field)
    raw_sub = data.get(sub_field)
    subcategory = raw_sub if sub_spec and raw_sub in sub_spec.choices else "other"

    location = data.get("location") or data.get("city") or "Not provided"
    ward_match = _WARD_RE.search(location)
    incident = data.get("incident_at")

    return ComplaintCreate(
        category=category,
        subcategory=subcategory,
        description=text,
        citizen_name=citizen_name or "Not provided",
        location=location[:200],
        ward=f"Ward {ward_match.group(1)}" if ward_match else None,
        language=language,
        incident_at=datetime.fromisoformat(incident["iso"]) if incident else None,
    )
