"""Request and response bodies. Kept separate from table models so the API can evolve independently."""

import re
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, computed_field, field_validator

from app.domain import (
    ALLOWED_TRANSITIONS,
    CONVERSATION_DISCLAIMER,
    SIMULATED_DISCLAIMER,
    Category,
    ConversationState,
    Language,
    MessageRole,
    Priority,
    PrioritySource,
    Status,
    as_utc,
    utcnow,
)

UTCDateTime = Annotated[datetime, AfterValidator(as_utc)]
Text = Annotated[str, StringConstraints(strip_whitespace=True)]

# Indian mobile: optional +91 / 91 / 0 prefix, then 10 digits starting 6-9.
_PHONE_RE = re.compile(r"^(?:\+?91|0)?([6-9]\d{9})$")


class ComplaintCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: Category
    subcategory: Annotated[Text, Field(min_length=1, max_length=50)] | None = None
    description: Annotated[Text, Field(min_length=10, max_length=2000)]
    citizen_name: Annotated[Text, Field(min_length=1, max_length=100)]
    phone: str | None = Field(default=None, description="Indian mobile number; stored as +91XXXXXXXXXX")
    location: Annotated[Text, Field(min_length=2, max_length=200)]
    ward: Annotated[Text, Field(min_length=1, max_length=100)] | None = None
    language: Language = Language.EN
    incident_at: UTCDateTime | None = Field(default=None, description="When the incident happened (ISO 8601)")

    @field_validator("phone")
    @classmethod
    def _normalize_phone(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        digits = re.sub(r"[\s\-()]", "", v)
        m = _PHONE_RE.match(digits)
        if not m:
            raise ValueError("must be a valid 10-digit Indian mobile number")
        return f"+91{m.group(1)}"

    @field_validator("incident_at")
    @classmethod
    def _not_in_future(cls, v: datetime | None) -> datetime | None:
        if v is not None and v > utcnow():
            raise ValueError("cannot be in the future")
        return v


class ComplaintRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ticket_id: str
    category: Category
    subcategory: str | None
    description: str
    citizen_name: str
    phone: str | None
    location: str
    ward: str | None
    language: Language
    priority: Priority
    priority_source: PrioritySource
    status: Status
    incident_at: UTCDateTime | None
    created_at: UTCDateTime
    updated_at: UTCDateTime
    # Present on every ticket so no client can display one without the label.
    simulated: Literal[True] = True
    disclaimer: Literal["SIMULATED – NOT SUBMITTED TO ANY GOVERNMENT DEPARTMENT"] = SIMULATED_DISCLAIMER

    @computed_field  # type: ignore[prop-decorator]
    @property
    def allowed_transitions(self) -> list[Status]:
        """Statuses the backend will accept next, in workflow order. UIs offer only these."""
        allowed = ALLOWED_TRANSITIONS[self.status]
        return [s for s in Status if s in allowed]


class ComplaintPage(BaseModel):
    items: list[ComplaintRead]
    total: int
    limit: int
    offset: int


class StatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Status
    note: Annotated[Text, Field(min_length=3, max_length=500, description="Why the status is changing (required)")]
    changed_by: Annotated[Text, Field(min_length=1, max_length=50)] = "admin"


class PriorityUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    priority: Priority
    reason: Annotated[Text, Field(min_length=3, max_length=500, description="Why the rule-based priority is overridden")]
    changed_by: Annotated[Text, Field(min_length=1, max_length=50)] = "admin"


class PriorityEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    complaint_id: int
    old_priority: Priority
    new_priority: Priority
    old_source: PrioritySource
    reason: str
    changed_at: UTCDateTime
    changed_by: str


class ComplaintStats(BaseModel):
    total: int
    by_status: dict[Status, int]
    by_category: dict[Category, int]
    by_priority: dict[Priority, int]
    open_critical: int = Field(description="Critical complaints not yet resolved, rejected or closed")
    simulated: Literal[True] = True


class AdminSessionOut(BaseModel):
    authenticated: Literal[True] = True
    demo_only: Literal[True] = True
    note: str = "Shared demo PIN. Not real authentication."


ESCALATION_DRAFT_BANNER = "DRAFT — NOT SENT TO ANY GOVERNMENT DEPARTMENT"


class EscalationDraftIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recipient: Annotated[Text, Field(min_length=3, max_length=300)] | None = Field(
        default=None, description="Replaces the recipient placeholder"
    )
    requested_action: Annotated[Text, Field(min_length=3, max_length=1000)] | None = None


class EscalationDraftOut(BaseModel):
    complaint_id: int
    ticket_id: str
    subject: str
    recipient: str
    requested_action: str
    body: str = Field(description="Full letter text, banner at top and bottom")
    generated_at: UTCDateTime
    draft: Literal[True] = True
    sent: Literal[False] = False
    disclaimer: Literal["DRAFT — NOT SENT TO ANY GOVERNMENT DEPARTMENT"] = ESCALATION_DRAFT_BANNER


class StatusEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    complaint_id: int
    old_status: Status | None
    new_status: Status
    note: str | None
    changed_at: UTCDateTime
    changed_by: str


# ---------------------------------------------------------------------------- conversations
# Public endpoints: responses contain only what the citizen said in this conversation, never
# other complaints or admin-only fields (phone, internal ids, status history).

SessionId = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]


class ConversationStart(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: Annotated[Text, Field(min_length=1, max_length=2000)] | None = Field(
        default=None, description="Optional first description of the problem"
    )
    language: Language | None = Field(default=None, description="Force a language; otherwise detected")
    citizen_name: Annotated[Text, Field(min_length=1, max_length=100)] | None = None


class ConversationMessageIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: Annotated[Text, Field(min_length=1, max_length=2000)]


class SafetyNoticeOut(BaseModel):
    kind: Literal["hazard", "emergency", "cyber_fraud", "sensitive"]
    text: str


class ActionOut(BaseModel):
    id: str  # confirm | correct | cancel | skip | start_over | category:<category>
    label: str


class SummaryItemOut(BaseModel):
    field: str
    label: str
    value: str


class TicketOut(BaseModel):
    ticket_id: str
    category: Category
    category_label: str
    priority: Priority
    priority_label: str
    summary: str
    next_steps: list[str]
    simulated: Literal[True] = True
    disclaimer: Literal[
        "This is a simulated ticket created for the Shikayat Saathi demo. "
        "Your complaint has NOT been submitted to any government department."
    ] = CONVERSATION_DISCLAIMER
    disclaimer_localized: str


class ConversationTurnOut(BaseModel):
    session_id: str
    state: ConversationState
    category: Category | None
    language: Language
    reply: str = Field(description="Full text to display and speak, in order")
    question: str | None = Field(description="The single question asked in this reply, if any")
    current_field: str | None
    optional: bool
    safety_notices: list[SafetyNoticeOut]
    actions: list[ActionOut]
    summary: list[SummaryItemOut] | None
    ticket: TicketOut | None
    error: str | None = Field(description="Why the last answer was not accepted, if it wasn't")


class ConversationMessageOut(BaseModel):
    role: MessageRole
    text: str  # assistant text is the full reply, safety notices included, as it was spoken
    created_at: UTCDateTime
    # Assistant messages only, so a reloaded page can render the last reply exactly as it was sent.
    question: str | None = None
    safety_notices: list[SafetyNoticeOut] = Field(default_factory=list)
    actions: list[ActionOut] = Field(default_factory=list)


class ConversationDetailOut(BaseModel):
    session_id: str
    state: ConversationState
    category: Category | None
    language: Language
    current_field: str | None
    collected: list[SummaryItemOut]
    messages: list[ConversationMessageOut]
    ticket: TicketOut | None
    created_at: UTCDateTime
    updated_at: UTCDateTime
