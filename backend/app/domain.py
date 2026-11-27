"""Domain vocabulary shared by models, schemas, services and (later) the conversation engine."""

from datetime import UTC, datetime, timedelta, timezone
from enum import StrEnum

SIMULATED_DISCLAIMER = "SIMULATED – NOT SUBMITTED TO ANY GOVERNMENT DEPARTMENT"

# Shown and spoken with every ticket the conversation creates.
CONVERSATION_DISCLAIMER = (
    "This is a simulated ticket created for the Shikayat Saathi demo. "
    "Your complaint has NOT been submitted to any government department."
)

# India has no daylight saving, so a fixed offset is exact and needs no tzdata.
IST = timezone(timedelta(hours=5, minutes=30), name="IST")


def utcnow() -> datetime:
    return datetime.now(UTC)


def as_utc(value: datetime) -> datetime:
    """Treat naive datetimes as UTC (SQLite drops tzinfo) and convert aware ones to UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


class Category(StrEnum):
    MUNICIPAL = "municipal"
    ELECTRICITY = "electricity"
    CYBER_FRAUD = "cyber_fraud"
    CONSUMER = "consumer"


class Priority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class PrioritySource(StrEnum):
    RULES = "rules"  # set by compute_priority()
    ADMIN = "admin"  # overridden by an admin


class Status(StrEnum):
    NEW = "new"
    ACKNOWLEDGED = "acknowledged"
    IN_PROGRESS = "in_progress"
    ESCALATED = "escalated"
    RESOLVED = "resolved"
    REJECTED = "rejected"
    CLOSED = "closed"


class Language(StrEnum):
    EN = "en"
    HI = "hi"
    HINGLISH = "hinglish"


# Allowed status changes. Anything not listed is rejected with HTTP 409.
ALLOWED_TRANSITIONS: dict[Status, frozenset[Status]] = {
    Status.NEW: frozenset({Status.ACKNOWLEDGED, Status.IN_PROGRESS, Status.REJECTED}),
    Status.ACKNOWLEDGED: frozenset({Status.IN_PROGRESS, Status.ESCALATED, Status.REJECTED}),
    Status.IN_PROGRESS: frozenset({Status.ESCALATED, Status.RESOLVED}),
    Status.ESCALATED: frozenset({Status.IN_PROGRESS, Status.RESOLVED}),
    Status.RESOLVED: frozenset({Status.CLOSED, Status.IN_PROGRESS}),  # in_progress = reopen
    Status.REJECTED: frozenset({Status.CLOSED}),
    Status.CLOSED: frozenset(),
}


def can_transition(old: Status, new: Status) -> bool:
    return new in ALLOWED_TRANSITIONS[old]


class ConversationState(StrEnum):
    INITIAL = "initial"  # waiting for the citizen to describe the problem
    COLLECTING = "collecting"  # asking for missing details (or the category)
    REVIEW = "review"  # citizen chose to correct something after seeing the summary
    AWAITING_CONFIRMATION = "awaiting_confirmation"  # summary shown, waiting for yes/change/cancel
    COMPLETED = "completed"  # simulated ticket created (terminal)
    CANCELLED = "cancelled"  # citizen cancelled; "start over" reopens


class MessageRole(StrEnum):
    CITIZEN = "citizen"
    ASSISTANT = "assistant"
