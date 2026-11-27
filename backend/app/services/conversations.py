"""Conversation lifecycle and persistence.

The state machine (app/engine/state_machine.py) decides what to say; this module loads and saves
state, records messages, and creates the simulated ticket exactly once.

Idempotency: a ticket is created only after a conditional UPDATE moves the conversation from
`awaiting_confirmation` to `completed`. SQLite serialises writers, so two concurrent "yes"
messages cannot both win; the loser replays the existing ticket.

Crash recovery: the complaint row stores `conversation_id` (unique) in the same INSERT that creates
it. So if the process dies after the complaint is written but before the conversation is linked,
the next request finds the complaint by that id, links it and shows the ticket. If it died after the
claim but before the INSERT, the claim is released once it is older than STALE_CLAIM and the
citizen is asked to confirm again. The unique index makes a second complaint impossible either way.
"""

from dataclasses import fields as dc_fields
from datetime import datetime, timedelta

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from app.ai.base import AIProvider
from app.domain import Category, ConversationState, Language, MessageRole, as_utc, utcnow
from app.engine.i18n import t
from app.engine.safety import redact_sensitive
from app.engine.state_machine import ConversationEngine, SessionData, Turn
from app.engine.summary import category_label, summary_items
from app.models import Complaint, Conversation, ConversationMessage
from app.schemas import (
    ActionOut,
    ConversationDetailOut,
    ConversationMessageOut,
    ConversationTurnOut,
    SafetyNoticeOut,
    SummaryItemOut,
    TicketOut,
)
from app.services.complaints import create_complaint
from app.engine.summary import build_complaint

S = ConversationState
# A claim with no complaint after this long is treated as interrupted and released.
STALE_CLAIM = timedelta(seconds=30)
_STATE_FIELDS = [f.name for f in dc_fields(SessionData)]


class ConversationNotFoundError(Exception):
    def __init__(self, session_id: str):
        super().__init__(f"Conversation {session_id} not found")


class ConversationClosedError(Exception):
    pass


# ---------------------------------------------------------------------------- public API


def start_conversation(
    session: Session,
    provider: AIProvider,
    *,
    message: str | None = None,
    language: Language | None = None,
    citizen_name: str | None = None,
    now: datetime | None = None,
) -> tuple[Conversation, Turn]:
    now = now or utcnow()
    conv = Conversation(
        language=language or Language.EN,
        language_locked=language is not None,
        citizen_name=citizen_name,
        created_at=now,
        updated_at=now,
    )
    session.add(conv)
    session.flush()
    engine = ConversationEngine(provider)
    data = _load(conv)
    turn = engine.start(data, message, now)
    return _finish(session, engine, conv, data, turn, now, citizen_said=bool(message and message.strip()))


def post_message(
    session: Session, provider: AIProvider, session_id: str, text: str, *, now: datetime | None = None
) -> tuple[Conversation, Turn]:
    now = now or utcnow()
    conv = get_conversation(session, session_id)
    recovered = _recover(session, conv, now)
    engine = ConversationEngine(provider)
    data = _load(conv)
    if conv.state is S.COMPLETED:
        turn = _completed_turn(session, engine, conv, data)
        turn.stored_text = redact_sensitive(text.strip())[0]
        return _finish(session, engine, conv, data, turn, now, citizen_said=True)
    turn = engine.handle(data, text, now)
    if recovered == "released" and not turn.create_ticket:
        turn.statements.insert(0, t("ticket_retry", data.language))
    return _finish(session, engine, conv, data, turn, now, citizen_said=True)


def cancel_conversation(
    session: Session, provider: AIProvider, session_id: str, *, now: datetime | None = None
) -> tuple[Conversation, Turn]:
    now = now or utcnow()
    conv = get_conversation(session, session_id)
    _recover(session, conv, now)
    if conv.state is S.COMPLETED:
        raise ConversationClosedError("This conversation already has a simulated ticket and cannot be cancelled")
    engine = ConversationEngine(provider)
    data = _load(conv)
    if conv.state is S.CANCELLED:
        turn = Turn(statements=[t("already_cancelled", data.language)], actions=["start_over"])
    else:
        turn = engine.cancel(data)
    return _finish(session, engine, conv, data, turn, now, citizen_said=False)


def get_conversation(session: Session, session_id: str) -> Conversation:
    conv = session.get(Conversation, session_id)
    if conv is None:
        raise ConversationNotFoundError(session_id)
    return conv


def get_messages(session: Session, session_id: str) -> list[ConversationMessage]:
    return list(
        session.exec(
            select(ConversationMessage)
            .where(ConversationMessage.conversation_id == session_id)
            .order_by(col(ConversationMessage.id))
        ).all()
    )


# ---------------------------------------------------------------------------- internals


def _load(conv: Conversation) -> SessionData:
    return SessionData(**{name: _copy(getattr(conv, name)) for name in _STATE_FIELDS})


def _store(conv: Conversation, data: SessionData) -> None:
    for name in _STATE_FIELDS:
        setattr(conv, name, _copy(getattr(data, name)))  # new objects so JSON columns are flagged dirty


def _copy(v):
    if isinstance(v, dict):
        return {k: _copy(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_copy(x) for x in v]
    return v


def _finish(
    session: Session,
    engine: ConversationEngine,
    conv: Conversation,
    data: SessionData,
    turn: Turn,
    now: datetime,
    *,
    citizen_said: bool,
) -> tuple[Conversation, Turn]:
    if citizen_said:
        session.add(ConversationMessage(conversation_id=conv.id, role=MessageRole.CITIZEN,
                                        text=turn.stored_text, created_at=now))

    if turn.create_ticket:
        complaint = _create_ticket_once(session, conv, data, now)
        if complaint is None:  # another request confirmed first: replay, never create a second ticket
            session.refresh(conv)
            data = _load(conv)
            new_turn = _completed_turn(session, engine, conv, data)
        else:
            new_turn = engine.ticket_turn(data, complaint.ticket_id, complaint.priority)
        new_turn.safety = turn.safety + new_turn.safety
        new_turn.stored_text = turn.stored_text
        turn = new_turn

    _store(conv, data)
    conv.updated_at = now
    session.add(conv)
    session.add(ConversationMessage(conversation_id=conv.id, role=MessageRole.ASSISTANT,
                                    text=turn.reply(data.language), meta=_meta(turn), created_at=now))
    session.commit()
    session.refresh(conv)
    return conv, turn


def _complaint_for(session: Session, conv: Conversation) -> Complaint | None:
    if conv.complaint_id is not None:
        return session.get(Complaint, conv.complaint_id)
    return session.exec(select(Complaint).where(Complaint.conversation_id == conv.id)).first()


def _link(session: Session, conv: Conversation, complaint: Complaint) -> None:
    conv.complaint_id = complaint.id
    conv.state = S.COMPLETED
    session.add(conv)
    session.commit()


def _release_claim(session: Session, conv_id: str) -> None:
    session.execute(
        update(Conversation).where(col(Conversation.id) == conv_id).values(state=S.AWAITING_CONFIRMATION)
    )
    session.commit()


def _recover(session: Session, conv: Conversation, now: datetime) -> str | None:
    """Repair a conversation left `completed` without a linked complaint. Returns what was done."""
    if conv.state is not S.COMPLETED or conv.complaint_id is not None:
        return None
    complaint = _complaint_for(session, conv)
    if complaint is not None:
        _link(session, conv, complaint)  # complaint was created; only the link was lost
        return "linked"
    if now - as_utc(conv.updated_at) >= STALE_CLAIM:
        _release_claim(session, conv.id)  # claimed, but the complaint was never written
        session.refresh(conv)
        return "released"
    return None  # another request is creating it right now


def _create_ticket_once(session: Session, conv: Conversation, data: SessionData, now: datetime) -> Complaint | None:
    claim = session.execute(
        update(Conversation)
        .where(
            col(Conversation.id) == conv.id,
            col(Conversation.state) == S.AWAITING_CONFIRMATION,
            col(Conversation.complaint_id).is_(None),
        )
        .values(state=S.COMPLETED, updated_at=now)
    )
    session.commit()
    if claim.rowcount != 1:  # type: ignore[attr-defined]
        return None
    assert data.category is not None
    payload = build_complaint(
        data.category, data.fields, description=data.description, notes=data.notes,
        language=data.language, citizen_name=data.citizen_name,
    )
    conv_id = conv.id
    try:
        complaint = create_complaint(session, payload, created_by="conversation", conversation_id=conv_id)
    except IntegrityError:
        # conversation_id already used: an earlier attempt created the complaint. Reuse it.
        session.rollback()
        complaint = session.exec(select(Complaint).where(Complaint.conversation_id == conv_id)).first()
        if complaint is None:
            _release_claim(session, conv_id)
            raise
    except Exception:
        session.rollback()
        _release_claim(session, conv_id)
        raise
    _link(session, conv, complaint)
    return complaint


def _completed_turn(session: Session, engine: ConversationEngine, conv: Conversation, data: SessionData) -> Turn:
    complaint = _complaint_for(session, conv)
    if complaint is None:
        raise ConversationClosedError("Your simulated ticket is still being created. Please try again in a moment.")
    if conv.complaint_id is None:
        _link(session, conv, complaint)
    return engine.completed_turn(data, complaint.ticket_id, complaint.priority)


def _meta(turn: Turn) -> dict:
    return {
        "question": turn.question,
        "actions": turn.actions,
        "safety": [flag.value for flag, _ in turn.safety],
        "safety_notices": [{"kind": flag.value, "text": text} for flag, text in turn.safety],
        "error": turn.error,
        "ticket_id": turn.ticket.ticket_id if turn.ticket else None,
    }


# ---------------------------------------------------------------------------- response builders


def _action_label(action: str, lang: Language) -> str:
    if action.startswith("category:"):
        return category_label(Category(action.split(":", 1)[1]), lang).capitalize()
    return t(f"action.{action}", lang)


def _ticket_out(turn: Turn) -> TicketOut | None:
    v = turn.ticket
    if v is None:
        return None
    return TicketOut(
        ticket_id=v.ticket_id, category=v.category, category_label=v.category_label, priority=v.priority,
        priority_label=v.priority_label, summary=v.summary, next_steps=v.next_steps,
        disclaimer_localized=v.disclaimer_localized,
    )


def turn_response(conv: Conversation, turn: Turn) -> ConversationTurnOut:
    lang = conv.language
    return ConversationTurnOut(
        session_id=conv.id,
        state=conv.state,
        category=conv.category,
        language=lang,
        reply=turn.reply(lang),
        question=turn.question,
        current_field=conv.current_field,
        optional=turn.optional,
        safety_notices=[SafetyNoticeOut(kind=flag.value, text=text) for flag, text in turn.safety],
        actions=[ActionOut(id=a, label=_action_label(a, lang)) for a in turn.actions],
        summary=[SummaryItemOut(field=i.field, label=i.label, value=i.value) for i in turn.summary]
        if turn.summary is not None else None,
        ticket=_ticket_out(turn),
        error=turn.error,
    )


def _message_out(m: ConversationMessage, lang: Language) -> ConversationMessageOut:
    meta = m.meta or {}
    return ConversationMessageOut(
        role=m.role,
        text=m.text,
        created_at=m.created_at,
        question=meta.get("question"),
        safety_notices=[SafetyNoticeOut(**n) for n in meta.get("safety_notices", [])],
        actions=[ActionOut(id=a, label=_action_label(a, lang)) for a in meta.get("actions", [])],
    )


def detail_response(session: Session, provider: AIProvider, conv: Conversation) -> ConversationDetailOut:
    _recover(session, conv, utcnow())
    data = _load(conv)
    collected = (
        [SummaryItemOut(field=i.field, label=i.label, value=i.value)
         for i in summary_items(conv.category, data.fields, data.skipped, conv.language)]
        if conv.category else []
    )
    ticket = None
    if conv.state is S.COMPLETED:
        ticket = _ticket_out(_completed_turn(session, ConversationEngine(provider), conv, _load(conv)))
    return ConversationDetailOut(
        session_id=conv.id,
        state=conv.state,
        category=conv.category,
        language=conv.language,
        current_field=conv.current_field,
        collected=collected,
        messages=[_message_out(m, conv.language) for m in get_messages(session, conv.id)],
        ticket=ticket,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
    )
