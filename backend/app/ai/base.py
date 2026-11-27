"""Language-understanding contract used by the conversation engine.

The state machine depends only on this interface. A future LLM provider must return the same
value shapes so the engine, validation and API stay unchanged.

Value conventions returned by `extract` and `parse_answer`:
- amount:   int rupees (0 = no money lost)
- datetime: {"iso": "<UTC ISO 8601>", "precision": "datetime" | "date"}
- duration: canonical "N unit(s)" (e.g. "1 month", "3 days"), "today", or the citizen's own words
- choice:   a code from the field's choices, or the citizen's own words if none matched
- other:    cleaned string

Safety detection and validation are deliberately NOT part of this interface: they live in
app/engine and stay deterministic whichever provider is used.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any

from app.domain import Category, Language


class Intent(StrEnum):
    NONE = "none"  # an ordinary answer
    CONFIRM = "confirm"
    DENY = "deny"
    CORRECT = "correct"
    CANCEL = "cancel"
    RESTART = "restart"
    REPEAT = "repeat"
    CONFUSED = "confused"
    SKIP = "skip"


# Generic names for "which detail" a correction refers to. The engine maps them to category fields.
CORRECTION_TARGETS = (
    "location",
    "amount",
    "date",
    "duration",
    "issue",
    "reference",
    "consumer_number",
    "company",
    "product",
    "resolution",
    "category",
)


@dataclass(frozen=True)
class Classification:
    category: Category | None  # None when confidence is insufficient
    confidence: float
    scores: dict[Category, float] = field(default_factory=dict)


@dataclass(frozen=True)
class CorrectionRequest:
    target: str | None  # one of CORRECTION_TARGETS, or None if not stated
    old: str | None = None  # the wrong value the citizen mentioned ("Indore" in "Indore nahi, Bhopal")
    new: str | None = None  # the corrected value, if given in the same message


@dataclass(frozen=True)
class Parsed:
    value: Any = None
    error: str | None = None  # error code, e.g. "invalid_amount"

    @property
    def ok(self) -> bool:
        return self.error is None and self.value is not None


class AIProvider(ABC):
    name: str

    @abstractmethod
    def detect_language(self, text: str) -> Language: ...

    @abstractmethod
    def classify(self, text: str, *, answering_category_question: bool = False) -> Classification: ...

    @abstractmethod
    def detect_intent(self, text: str) -> Intent: ...

    @abstractmethod
    def parse_correction(self, text: str) -> CorrectionRequest: ...

    @abstractmethod
    def correction_remainder(self, text: str) -> str:
        """Text left after removing correction words and fillers ("galat hai" -> "")."""

    @abstractmethod
    def extract(self, text: str, category: Category, now: datetime) -> dict[str, Any]:
        """Fields stated confidently anywhere in free text. Must not guess."""

    @abstractmethod
    def parse_answer(
        self, category: Category, field_name: str, kind: str, text: str, now: datetime, *, day_hint: str | None = None
    ) -> Parsed:
        """Interpret a direct answer to the question for `field_name`.

        For date kinds, a relative day that could be past or future ("kal") must return
        Parsed(value={"word": "kal"}, error="ambiguous_day") unless `day_hint` ("past"/"future") resolves it.
        """

    @abstractmethod
    def resolve_relative_day(self, text: str) -> str | None:
        """Answer to "yesterday or tomorrow?": 'past', 'future' or None if unclear."""
