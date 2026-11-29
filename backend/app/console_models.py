"""National-console tables (docs/plan/02 §1). All datetimes UTC. Ids exposed outside are uuid4 hex strings."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Column, UniqueConstraint
from sqlmodel import Field, SQLModel

from app.domain import utcnow

__all__ = [
    "GeoState", "GeoDistrict", "GeoArea", "DepartmentRow", "Office", "AppUser", "UserScope", "AuthSession",
    "Note", "ComplaintAssignee", "AssignmentEvent", "CitizenFollowup", "CallRecord", "CallBridge",
    "NotificationOutbox", "FollowUpTask", "FollowUpAttempt", "ActionToken",
]


def _uuid() -> str:
    return uuid.uuid4().hex


def _json(nullable: bool = True) -> Any:
    return Field(default=None, sa_column=Column(JSON, nullable=nullable))


# ------------------------------------------------------------------------------------------ geography
class GeoState(SQLModel, table=True):
    __tablename__ = "geo_state"
    lgd_code: int = Field(primary_key=True)
    iso_code: str = Field(max_length=4, index=True)
    name_en: str = Field(max_length=80)
    name_hi: str = Field(max_length=80)
    aliases: list[str] | None = _json()
    active: bool = Field(default=True)


class GeoDistrict(SQLModel, table=True):
    __tablename__ = "geo_district"
    lgd_code: int = Field(primary_key=True)
    state_code: int = Field(foreign_key="geo_state.lgd_code", index=True)
    name_en: str = Field(max_length=80)
    name_hi: str = Field(max_length=80)
    aliases: list[str] | None = _json()


class GeoArea(SQLModel, table=True):
    __tablename__ = "geo_area"
    lgd_code: int = Field(primary_key=True)
    district_code: int = Field(foreign_key="geo_district.lgd_code", index=True)
    state_code: int = Field(index=True)
    kind: str = Field(default="ward", max_length=16)  # ward|ulb|block|gram_panchayat
    parent_area_code: int | None = Field(default=None)
    name_en: str = Field(max_length=120)
    name_hi: str = Field(max_length=120)
    aliases: list[str] | None = _json()
    pincodes: list[str] | None = _json()
    source: str = Field(default="local", max_length=8)  # lgd|local


# ------------------------------------------------------------------------------------- departments / offices
class DepartmentRow(SQLModel, table=True):
    __tablename__ = "department"
    code: str = Field(primary_key=True, max_length=32)
    name_en: str = Field(max_length=80)
    name_hi: str = Field(max_length=80)
    helpline: str | None = Field(default=None, max_length=20)
    default_sla_hours: int
    subcategories: dict[str, Any] | None = _json()
    active: bool = Field(default=True)


class Office(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("department_code", "level", "state_code", "district_code", "area_code",
                                       name="uq_office_jurisdiction"),)
    id: int | None = Field(default=None, primary_key=True)
    department_code: str = Field(max_length=32, index=True)
    level: str = Field(max_length=10)  # national|state|district|area
    state_code: int | None = Field(default=None, index=True)
    district_code: int | None = Field(default=None, index=True)
    area_code: int | None = Field(default=None)
    name_en: str = Field(max_length=200)
    name_hi: str = Field(max_length=200)
    phone: str | None = Field(default=None, max_length=40)  # public office line, read out to citizens
    address_en: str | None = Field(default=None, max_length=300)
    office_hours: str | None = Field(default=None, max_length=80)
    sla_policy: dict[str, Any] | None = _json()
    head_user_id: str | None = Field(default=None, max_length=32)
    next_steps_en: str | None = Field(default=None, max_length=500)
    next_steps_hi: str | None = Field(default=None, max_length=500)
    seed_key: str | None = Field(default=None, max_length=80, unique=True)
    active: bool = Field(default=True)


# ------------------------------------------------------------------------------------------ users / auth
class AppUser(SQLModel, table=True):
    __tablename__ = "app_user"
    id: str = Field(default_factory=_uuid, primary_key=True, max_length=32)
    email: str = Field(max_length=200, unique=True, index=True)
    name: str = Field(max_length=120)
    designation: str | None = Field(default=None, max_length=120)
    role: str = Field(max_length=16, index=True)  # super_admin|dept_admin|officer
    password_hash: str | None = Field(default=None, max_length=300)  # None = can't sign in (placeholder staff)
    status: str = Field(default="active", max_length=10)  # active|disabled
    office_id: int | None = Field(default=None, index=True)
    phone_enc: str | None = Field(default=None, max_length=200)
    phone_hash: str | None = Field(default=None, max_length=64)
    phone_last4: str | None = Field(default=None, max_length=4)
    on_leave_until: datetime | None = Field(default=None)
    failed_logins: int = Field(default=0)
    lock_count: int = Field(default=0)
    locked_until: datetime | None = Field(default=None)
    last_login_at: datetime | None = Field(default=None)
    demo_account: bool = Field(default=False)
    seed_key: str | None = Field(default=None, max_length=80, unique=True)
    created_at: datetime = Field(default_factory=utcnow)


class UserScope(SQLModel, table=True):
    __tablename__ = "user_scope"
    id: int | None = Field(default=None, primary_key=True)
    user_id: str = Field(foreign_key="app_user.id", index=True, max_length=32)
    department_code: str | None = Field(default=None, max_length=32)  # None only for super_admin
    level: str = Field(max_length=10)  # national|state|district|area
    state_code: int | None = Field(default=None)
    district_code: int | None = Field(default=None)
    area_code: int | None = Field(default=None)


class AuthSession(SQLModel, table=True):
    __tablename__ = "auth_session"
    id_hash: str = Field(primary_key=True, max_length=64)  # SHA-256 of the cookie value
    user_id: str = Field(foreign_key="app_user.id", index=True, max_length=32)
    created_at: datetime = Field(default_factory=utcnow)
    last_seen_at: datetime = Field(default_factory=utcnow)
    expires_at: datetime
    ip: str | None = Field(default=None, max_length=64)
    user_agent: str | None = Field(default=None, max_length=200)
    revoked_at: datetime | None = Field(default=None)


# ------------------------------------------------------------------------------------------ work tables
class Note(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    complaint_id: int = Field(foreign_key="complaint.id", index=True)
    author_user_id: str | None = Field(default=None, max_length=32)
    author_name: str = Field(max_length=120)
    visibility: str = Field(max_length=10)  # internal|citizen
    text: str = Field(max_length=2000)
    created_at: datetime = Field(default_factory=utcnow)


class ComplaintAssignee(SQLModel, table=True):
    __tablename__ = "complaint_assignee"
    __table_args__ = (UniqueConstraint("complaint_id", "user_id", name="uq_assignee"),)
    id: int | None = Field(default=None, primary_key=True)
    complaint_id: int = Field(foreign_key="complaint.id", index=True)
    user_id: str = Field(foreign_key="app_user.id", index=True, max_length=32)
    role: str = Field(max_length=8)  # lead|support
    active: bool = Field(default=True)
    assigned_at: datetime = Field(default_factory=utcnow)
    assigned_by_kind: str = Field(default="rule", max_length=8)  # rule|user
    reason: str | None = Field(default=None, max_length=300)


class AssignmentEvent(SQLModel, table=True):
    __tablename__ = "assignment_event"
    id: int | None = Field(default=None, primary_key=True)
    complaint_id: int = Field(foreign_key="complaint.id", index=True)
    user_id: str | None = Field(default=None, max_length=32)
    user_name: str | None = Field(default=None, max_length=120)
    action: str = Field(max_length=16)  # added|removed|lead_changed
    role: str | None = Field(default=None, max_length=8)
    reason: str | None = Field(default=None, max_length=300)
    actor_user_id: str | None = Field(default=None, max_length=32)
    actor_name: str = Field(default="system", max_length=120)
    created_at: datetime = Field(default_factory=utcnow)


class CitizenFollowup(SQLModel, table=True):
    __tablename__ = "citizen_followup"
    id: str = Field(default_factory=_uuid, primary_key=True, max_length=32)
    complaint_id: int = Field(foreign_key="complaint.id", index=True)
    source: str = Field(default="voice", max_length=8)
    provider_call_id: str | None = Field(default=None, max_length=80)
    text: str = Field(max_length=2000)  # redacted
    created_at: datetime = Field(default_factory=utcnow)


class CallRecord(SQLModel, table=True):
    __tablename__ = "call_record"
    __table_args__ = (UniqueConstraint("provider_call_id", "event", name="uq_call_record_event"),)
    id: int | None = Field(default=None, primary_key=True)
    provider_call_id: str = Field(max_length=80, index=True)
    event: str = Field(default="all_processing_completed", max_length=60)
    kind: str = Field(default="inbound", max_length=20)  # inbound|bridge|officer_followup|citizen_update
    complaint_id: int | None = Field(default=None, index=True)
    direction: str | None = Field(default=None, max_length=10)
    status: str | None = Field(default=None, max_length=40)
    sub_status: str | None = Field(default=None, max_length=80)
    from_hash: str | None = Field(default=None, max_length=64)
    duration_s: int | None = Field(default=None)
    transcript_redacted: Any = _json()
    recording_url: str | None = Field(default=None, max_length=600)
    raw_webhook_redacted: dict[str, Any] | None = _json()
    simulated: bool = Field(default=False)
    received_at: datetime = Field(default_factory=utcnow)


class CallBridge(SQLModel, table=True):
    __tablename__ = "call_bridge"
    id: str = Field(default_factory=_uuid, primary_key=True, max_length=32)
    complaint_id: int = Field(foreign_key="complaint.id", index=True)
    officer_user_id: str = Field(foreign_key="app_user.id", index=True, max_length=32)
    # requested|dialing_officer|connected|completed|officer_no_answer|citizen_no_answer|officer_busy|
    # officer_declined|wrong_officer|failed|not_sent
    status: str = Field(default="requested", max_length=20)
    direction: str = Field(default="officer_to_citizen", max_length=20)
    reason: str | None = Field(default=None, max_length=300)
    provider_bridge_id: str | None = Field(default=None, max_length=80)
    outbox_id: str | None = Field(default=None, max_length=32)
    duration_s: int | None = Field(default=None)
    failure_reason: str | None = Field(default=None, max_length=500)
    retry_after: datetime | None = Field(default=None)
    note: str | None = Field(default=None, max_length=500)
    created_at: datetime = Field(default_factory=utcnow, index=True)
    ended_at: datetime | None = Field(default=None)


class NotificationOutbox(SQLModel, table=True):
    __tablename__ = "notification_outbox"
    id: str = Field(default_factory=_uuid, primary_key=True, max_length=32)
    complaint_id: int | None = Field(default=None, index=True)
    audience: str = Field(max_length=8)  # citizen|officer
    target_user_id: str | None = Field(default=None, max_length=32)
    channel: str = Field(max_length=16)  # sms|citizen_update|officer_followup|officer_connect
    template: str = Field(max_length=40)
    text: str | None = Field(default=None, max_length=1000)
    payload: dict[str, Any] | None = _json()  # never holds a phone number or action token
    to_phone_hash: str | None = Field(default=None, max_length=64)
    to_phone_last4: str | None = Field(default=None, max_length=4)
    # sent|not_sent|logged_not_sent|failed|simulated
    status: str = Field(max_length=16, index=True)
    last_error: str | None = Field(default=None, max_length=500)
    provider_call_id: str | None = Field(default=None, max_length=80, index=True)
    outcome: str | None = Field(default=None, max_length=40)  # answered|no_answer|... from the webhook
    simulated: bool = Field(default=False)
    created_at: datetime = Field(default_factory=utcnow, index=True)
    sent_at: datetime | None = Field(default=None)


class FollowUpTask(SQLModel, table=True):
    __tablename__ = "followup_task"
    id: str = Field(default_factory=_uuid, primary_key=True, max_length=32)
    complaint_id: int = Field(foreign_key="complaint.id", index=True)
    trigger: str = Field(max_length=24, index=True)
    status: str = Field(default="open", max_length=10, index=True)  # open|satisfied|exhausted|cancelled
    current_step: int = Field(default=0)
    opened_at: datetime = Field(default_factory=utcnow)
    next_step_at: datetime | None = Field(default=None, index=True)
    closed_at: datetime | None = Field(default=None)
    closed_reason: str | None = Field(default=None, max_length=300)
    simulated: bool = Field(default=False)


class FollowUpAttempt(SQLModel, table=True):
    __tablename__ = "followup_attempt"
    id: str = Field(default_factory=_uuid, primary_key=True, max_length=32)
    task_id: str = Field(foreign_key="followup_task.id", index=True, max_length=32)
    complaint_id: int = Field(index=True)
    step: int
    level: str = Field(max_length=16)  # assignee|office_head|state_admin|super_admin
    target_user_id: str | None = Field(default=None, max_length=32)
    target_name: str | None = Field(default=None, max_length=120)
    channel: str = Field(max_length=10)  # sms|voice|console
    outbox_id: str | None = Field(default=None, max_length=32)
    status: str = Field(max_length=16)  # mirrors the outbox row, or "console"
    reason: str | None = Field(default=None, max_length=500)
    outcome: str | None = Field(default=None, max_length=40)
    provider_call_id: str | None = Field(default=None, max_length=80)
    simulated: bool = Field(default=False)
    at: datetime = Field(default_factory=utcnow, index=True)


class ActionToken(SQLModel, table=True):
    """Single-use token sent to the voice platform in custom_args; bound to one purpose, user/complaint and object."""

    __tablename__ = "action_token"
    token_hash: str = Field(primary_key=True, max_length=64)
    purpose: str = Field(max_length=20)  # officer_ack|bridge_outcome|citizen_response
    complaint_id: int = Field(index=True)
    user_id: str | None = Field(default=None, max_length=32)
    object_id: str = Field(max_length=32)  # followup_attempt / call_bridge / notification id
    expires_at: datetime
    used_at: datetime | None = Field(default=None)
    created_at: datetime = Field(default_factory=utcnow)
