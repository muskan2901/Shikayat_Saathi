"""Which details each category needs, in what order, and how answers are validated.

Validation is provider-independent: whatever understands the text (mock or a future LLM),
these checks decide whether the value is acceptable.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from app.domain import Category

# Special values of Conversation.current_field
ASK_CATEGORY = "category"
ASK_WHICH_FIELD = "correction_target"

MAX_AMOUNT = 10_00_00_000  # ₹10 crore
CLOCK_SKEW = timedelta(minutes=5)


def _always(_: dict[str, Any]) -> bool:
    return True


@dataclass(frozen=True)
class FieldSpec:
    name: str
    kind: str  # choice | location | duration | amount | datetime | date | reference | account_number | period | product | text
    required: bool = True
    relevant: Callable[[dict[str, Any]], bool] = _always
    choices: tuple[str, ...] = ()
    max_age_days: int = 5 * 365


def _electricity_billing(f: dict[str, Any]) -> bool:
    return f.get("issue_type") in ("billing", "meter")


def _electricity_not_billing(f: dict[str, Any]) -> bool:
    return f.get("issue_type") != "billing"


CATEGORY_FIELDS: dict[Category, tuple[FieldSpec, ...]] = {
    Category.MUNICIPAL: (
        FieldSpec("issue_type", "choice",
                  choices=("streetlight", "garbage", "water_supply", "waterlogging", "drainage", "road", "stray_animals")),
        FieldSpec("location", "location"),
        FieldSpec("duration", "duration"),
    ),
    Category.ELECTRICITY: (
        FieldSpec("issue_type", "choice", choices=("outage", "billing", "meter", "voltage", "hazard", "connection")),
        FieldSpec("consumer_number", "account_number", required=False, relevant=_electricity_billing),
        FieldSpec("location", "location"),
        FieldSpec("billing_period", "period", relevant=lambda f: f.get("issue_type") == "billing"),
        FieldSpec("duration", "duration", relevant=_electricity_not_billing),
    ),
    Category.CYBER_FRAUD: (
        FieldSpec("fraud_type", "choice",
                  choices=("upi_fraud", "otp_fraud", "phishing", "card_fraud", "investment_scam",
                           "online_shopping_fraud", "loan_app_fraud")),
        FieldSpec("amount", "amount"),
        FieldSpec("incident_at", "datetime"),
        FieldSpec("transaction_ref", "reference", required=False),
        FieldSpec("city", "location"),
    ),
    Category.CONSUMER: (
        FieldSpec("product", "product"),
        FieldSpec("company", "text"),
        FieldSpec("problem", "choice",
                  choices=("defective", "refund", "delivery", "overcharging", "warranty", "service")),
        FieldSpec("purchase_date", "date", required=False, max_age_days=10 * 365),
        FieldSpec("amount", "amount", required=False),
        FieldSpec("resolution", "choice", choices=("refund", "replacement", "repair", "compensation")),
        FieldSpec("city", "location"),
    ),
}

# Generic correction targets (app/ai/base.py) -> field name, per category.
TARGET_FIELDS: dict[str, dict[Category, tuple[str, ...]]] = {
    "location": {Category.MUNICIPAL: ("location",), Category.ELECTRICITY: ("location",),
                 Category.CYBER_FRAUD: ("city",), Category.CONSUMER: ("city",)},
    "amount": {Category.CYBER_FRAUD: ("amount",), Category.CONSUMER: ("amount",)},
    "date": {Category.CYBER_FRAUD: ("incident_at",), Category.CONSUMER: ("purchase_date",),
             Category.MUNICIPAL: ("duration",), Category.ELECTRICITY: ("billing_period", "duration")},
    "duration": {Category.MUNICIPAL: ("duration",), Category.ELECTRICITY: ("duration", "billing_period")},
    "issue": {Category.MUNICIPAL: ("issue_type",), Category.ELECTRICITY: ("issue_type",),
              Category.CYBER_FRAUD: ("fraud_type",), Category.CONSUMER: ("problem",)},
    "reference": {Category.CYBER_FRAUD: ("transaction_ref",)},
    "consumer_number": {Category.ELECTRICITY: ("consumer_number",)},
    "company": {Category.CONSUMER: ("company",)},
    "product": {Category.CONSUMER: ("product",)},
    "resolution": {Category.CONSUMER: ("resolution",)},
}

# Location-like fields carry over when the category changes.
EQUIVALENT_FIELDS = {"location": "city", "city": "location"}


def specs(category: Category) -> tuple[FieldSpec, ...]:
    return CATEGORY_FIELDS[category]


def spec(category: Category, name: str) -> FieldSpec | None:
    return next((s for s in CATEGORY_FIELDS[category] if s.name == name), None)


def relevant_specs(category: Category, fields: dict[str, Any]) -> list[FieldSpec]:
    return [s for s in CATEGORY_FIELDS[category] if s.relevant(fields)]


def next_missing(category: Category, fields: dict[str, Any], skipped: list[str]) -> FieldSpec | None:
    for s in relevant_specs(category, fields):
        if s.name not in fields and s.name not in skipped:
            return s
    return None


def field_for_target(target: str, category: Category, fields: dict[str, Any]) -> str | None:
    if target == "category":
        return ASK_CATEGORY
    relevant = {s.name for s in relevant_specs(category, fields)}
    for name in TARGET_FIELDS.get(target, {}).get(category, ()):
        if name in relevant:
            return name
    return None


def validate(s: FieldSpec, value: Any, now: datetime) -> str | None:
    """Return an error code, or None if the value is acceptable."""
    if s.kind == "amount":
        if not isinstance(value, int) or value < 0:
            return "invalid_amount"
        if value > MAX_AMOUNT:
            return "amount_too_large"
    elif s.kind in ("datetime", "date"):
        try:
            when = datetime.fromisoformat(value["iso"])
        except (TypeError, KeyError, ValueError):
            return "invalid_date"
        if when > now + CLOCK_SKEW:
            return "future_date"
        if when < now - timedelta(days=s.max_age_days):
            return "too_old"
    elif isinstance(value, str):
        if not (2 <= len(value.strip()) <= 200):
            return "invalid_text"
    else:
        return "invalid_text"
    return None
