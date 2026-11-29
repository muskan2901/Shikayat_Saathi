"""SQLModel table definitions. All datetimes are stored in UTC."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel

from app.domain import (
    Category,
    ConversationState,
    Language,
    MessageRole,
    Priority,
    PrioritySource,
    Status,
    utcnow,
)


class Complaint(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    ticket_id: str = Field(max_length=32, unique=True, index=True)
    category: Category = Field(index=True)
    subcategory: str | None = Field(default=None, max_length=50)
    description: str = Field(max_length=2000)
    citizen_name: str = Field(max_length=100)
    phone: str | None = Field(default=None, max_length=16)
    location: str = Field(max_length=200, index=True)
    ward: str | None = Field(default=None, max_length=100)
    language: Language = Field(default=Language.EN)
    priority: Priority = Field(index=True)
    priority_source: PrioritySource = Field(default=PrioritySource.RULES)
    status: Status = Field(default=Status.NEW, index=True)
    # When the incident happened, if known. Drives the cyber-fraud 24-hour rule.
    incident_at: datetime | None = Field(default=None)
    # Stable key for sample data so seeding is idempotent. Null for real submissions.
    seed_key: str | None = Field(default=None, max_length=64, unique=True, index=True)
    # The conversation that created this complaint, written in the same INSERT as the complaint.
    # Unique, so a conversation can never produce two complaints, and its ticket can always be
    # found again even if the conversation row was never linked (e.g. crash after creation).
    conversation_id: str | None = Field(default=None, max_length=32, unique=True, index=True)
    created_at: datetime = Field(default_factory=utcnow, index=True)
    updated_at: datetime = Field(default_factory=utcnow)

    # ---- national console (additive, all nullable; see docs/plan/02 §1.4) ----
    department_code: str | None = Field(default=None, max_length=32, index=True)
    state_code: int | None = Field(default=None, index=True)
    district_code: int | None = Field(default=None, index=True)
    area_code: int | None = Field(default=None, index=True)
    pincode: str | None = Field(default=None, max_length=6)
    location_text: str | None = Field(default=None, max_length=300)
    landmark_text: str | None = Field(default=None, max_length=200)
    office_id: int | None = Field(default=None, index=True)
    routing_level: str | None = Field(default=None, max_length=16)  # area|district|state|national|general_queue
    primary_assignee_id: str | None = Field(default=None, max_length=32, index=True)
    ack_due_at: datetime | None = Field(default=None)
    first_action_due_at: datetime | None = Field(default=None)
    sla_due_at: datetime | None = Field(default=None, index=True)
    sla_breached_at: datetime | None = Field(default=None)
    acknowledged_at: datetime | None = Field(default=None)
    first_action_at: datetime | None = Field(default=None)
    resolved_at: datetime | None = Field(default=None)
    terminal_at: datetime | None = Field(default=None)  # first time it became resolved or rejected
    last_officer_update_at: datetime | None = Field(default=None)
    source: str | None = Field(default="web", max_length=8)  # web|voice|admin
    language_code: str | None = Field(default=None, max_length=12)  # hi, en, hinglish, mr, ta, ...
    provider_call_id: str | None = Field(default=None, max_length=80, index=True)
    idempotency_key: str | None = Field(default=None, max_length=160)
    idempotency_hash: str | None = Field(default=None, max_length=64)
    # Phone: ciphertext + HMAC hash + last 4. The legacy `phone` column is cleared once encrypted.
    caller_phone_enc: str | None = Field(default=None, max_length=200)
    caller_phone_hash: str | None = Field(default=None, max_length=64, index=True)
    caller_phone_last4: str | None = Field(default=None, max_length=4)
    summary_en: str | None = Field(default=None, max_length=500)
    fields: dict[str, Any] | None = Field(default=None, sa_column=Column("fields", JSON, nullable=True))
    urgency_flags: list[str] | None = Field(default=None, sa_column=Column("urgency_flags", JSON, nullable=True))


class StatusEvent(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    complaint_id: int = Field(foreign_key="complaint.id", index=True)
    old_status: Status | None = Field(default=None)  # None for the creation event
    new_status: Status
    note: str | None = Field(default=None, max_length=500)
    changed_at: datetime = Field(default_factory=utcnow)
    changed_by: str = Field(max_length=50)
    actor_user_id: str | None = Field(default=None, max_length=32)
    actor_kind: str | None = Field(default=None, max_length=16)  # user|citizen|system|api_client
    citizen_visible: bool | None = Field(default=None)


class PriorityEvent(SQLModel, table=True):
    """Every admin priority override, with the reason given."""

    id: int | None = Field(default=None, primary_key=True)
    complaint_id: int = Field(foreign_key="complaint.id", index=True)
    old_priority: Priority
    new_priority: Priority
    old_source: PrioritySource
    reason: str = Field(max_length=500)
    changed_at: datetime = Field(default_factory=utcnow)
    changed_by: str = Field(max_length=50)


class AdminAuthFailure(SQLModel, table=True):
    """Wrong admin PINs, for the lockout. In the database so all workers share it and it survives restarts."""

    id: int | None = Field(default=None, primary_key=True)
    client_key: str = Field(max_length=64, index=True)
    failed_at: datetime = Field(default_factory=utcnow, index=True)


def _new_session_id() -> str:
    return uuid.uuid4().hex


def _json_list() -> Any:
    return Field(default_factory=list, sa_column=Column(JSON, nullable=False))


class Conversation(SQLModel, table=True):
    """Server-side state of one complaint conversation. Survives restarts."""

    id: str = Field(default_factory=_new_session_id, primary_key=True, max_length=32)
    state: ConversationState = Field(default=ConversationState.INITIAL, index=True)
    category: Category | None = Field(default=None)
    language: Language = Field(default=Language.EN)
    language_locked: bool = Field(default=False)  # True once chosen by the client or detected
    citizen_name: str | None = Field(default=None, max_length=100)
    description: str = Field(default="", max_length=4000)  # the citizen's own words
    # Collected values keyed by field name (see app/engine/fields.py).
    fields: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    skipped: list[str] = _json_list()  # optional fields the citizen chose to skip
    current_field: str | None = Field(default=None, max_length=40)  # what the last question asked for
    last_answered: list[str] = _json_list()  # fields filled by the latest citizen message
    safety_shown: list[str] = _json_list()  # safety notices already given (shown once each)
    notes: list[str] = _json_list()  # citizen messages that reported a hazard or emergency
    attempts: int = Field(default=0)  # consecutive unclear answers to the current question
    # Answer waiting on a clarification such as "kal = yesterday or tomorrow?"
    pending: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON, nullable=True))
    # unique=True: a conversation can be linked to at most one complaint.
    complaint_id: int | None = Field(default=None, foreign_key="complaint.id", unique=True)
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class ConversationMessage(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    conversation_id: str = Field(foreign_key="conversation.id", index=True, max_length=32)
    role: MessageRole
    text: str = Field(max_length=8000)  # citizen text is stored with OTPs/PINs/card numbers redacted
    meta: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    created_at: datetime = Field(default_factory=utcnow)


# National-console tables live in their own module; importing it here registers them with SQLModel.metadata
# wherever app.models is imported (init_db, seed reset).
from app.console_models import *  # noqa: E402,F401,F403
