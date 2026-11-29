from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlmodel import Session

from app.auth import get_principal
from app.authz import Principal
from app.db import get_session
from app.domain import Category, Priority, Status
from app.schemas import (
    ComplaintCreate,
    ComplaintPage,
    ComplaintRead,
    EscalationDraftIn,
    EscalationDraftOut,
    PriorityEventRead,
    PriorityUpdate,
    StatusEventRead,
    StatusUpdate,
)
from app.phone import mask
from app.services import complaints as svc
from app.services.escalation import build_draft

router = APIRouter(prefix="/api/complaints", tags=["complaints"])

SessionDep = Annotated[Session, Depends(get_session)]
PrincipalDep = Annotated[Principal, Depends(get_principal)]


def _console_read(complaint) -> ComplaintRead:
    """Console view: the phone is never returned, only its masked form ("+91 ••••• ••210")."""
    read = ComplaintRead.model_validate(complaint)
    read.phone = mask(complaint.caller_phone_last4)
    return read


@router.post("", response_model=ComplaintRead, status_code=status.HTTP_201_CREATED)
def create_complaint(body: ComplaintCreate, session: SessionDep):
    """Create a SIMULATED complaint. Open to citizens; nothing is sent to any department.

    The response echoes the citizen's own phone back to them (it is what they just typed); it is stored
    encrypted and no console response ever shows it."""
    complaint = svc.create_complaint(session, body)
    read = ComplaintRead.model_validate(complaint)
    read.phone = body.phone
    return read


@router.get("", response_model=ComplaintPage)
def list_complaints(
    session: SessionDep,
    principal: PrincipalDep,
    category: Category | None = None,
    status: Status | None = None,
    priority: Priority | None = None,
    location: Annotated[str | None, Query(max_length=100, description="Substring of location or ward")] = None,
    q: Annotated[str | None, Query(max_length=100, description="Search ticket ID, location or ward")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    items, total = svc.list_complaints(
        session,
        principal=principal,
        category=category,
        status=status,
        priority=priority,
        location=location,
        q=q,
        limit=limit,
        offset=offset,
    )
    return ComplaintPage(
        items=[_console_read(c) for c in items], total=total, limit=limit, offset=offset
    )


@router.get("/{complaint_id}", response_model=ComplaintRead)
def get_complaint(complaint_id: int, session: SessionDep, principal: PrincipalDep):
    return _console_read(svc.get_complaint(session, complaint_id, principal=principal))


@router.patch("/{complaint_id}/status", response_model=ComplaintRead)
def update_status(complaint_id: int, body: StatusUpdate, session: SessionDep, principal: PrincipalDep):
    svc.get_complaint(session, complaint_id, principal=principal)  # scope check (404 when out of scope)
    changed_by = body.changed_by if principal.via == "pin" else principal.name[:50]
    return _console_read(svc.update_status(session, complaint_id, body.status, note=body.note, changed_by=changed_by,
                                           actor_user_id=principal.user_id))


@router.patch("/{complaint_id}/priority", response_model=ComplaintRead)
def update_priority(complaint_id: int, body: PriorityUpdate, session: SessionDep, principal: PrincipalDep):
    """Admin override of the rule-based priority. A reason is required and logged."""
    svc.get_complaint(session, complaint_id, principal=principal)
    changed_by = body.changed_by if principal.via == "pin" else principal.name[:50]
    return _console_read(svc.update_priority(session, complaint_id, body.priority, reason=body.reason,
                                             changed_by=changed_by))


@router.get("/{complaint_id}/priority-history", response_model=list[PriorityEventRead])
def get_priority_history(complaint_id: int, session: SessionDep, principal: PrincipalDep):
    svc.get_complaint(session, complaint_id, principal=principal)
    return svc.get_priority_history(session, complaint_id)


@router.post("/{complaint_id}/escalation-draft", response_model=EscalationDraftOut)
def escalation_draft(complaint_id: int, session: SessionDep, principal: PrincipalDep,
                     body: EscalationDraftIn | None = None):
    """Generate a formal letter draft. Nothing is stored, emailed or submitted."""
    complaint = svc.get_complaint(session, complaint_id, principal=principal)
    draft = build_draft(
        complaint,
        recipient=body.recipient if body else None,
        requested_action=body.requested_action if body else None,
    )
    return EscalationDraftOut(
        complaint_id=complaint.id,  # type: ignore[arg-type]
        ticket_id=complaint.ticket_id,
        subject=draft.subject,
        recipient=draft.recipient,
        requested_action=draft.requested_action,
        body=draft.body,
        generated_at=draft.generated_at,
    )


@router.get("/{complaint_id}/history", response_model=list[StatusEventRead])
def get_history(complaint_id: int, session: SessionDep, principal: PrincipalDep):
    svc.get_complaint(session, complaint_id, principal=principal)
    return svc.get_history(session, complaint_id)
