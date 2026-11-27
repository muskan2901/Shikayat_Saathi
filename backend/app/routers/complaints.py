from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlmodel import Session

from app.db import get_session
from app.deps import require_admin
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
from app.services import complaints as svc
from app.services.escalation import build_draft

router = APIRouter(prefix="/api/complaints", tags=["complaints"])

SessionDep = Annotated[Session, Depends(get_session)]
Admin = Depends(require_admin)


@router.post("", response_model=ComplaintRead, status_code=status.HTTP_201_CREATED)
def create_complaint(body: ComplaintCreate, session: SessionDep):
    """Create a SIMULATED complaint. Open to citizens; nothing is sent to any department."""
    return svc.create_complaint(session, body)


@router.get("", response_model=ComplaintPage, dependencies=[Admin])
def list_complaints(
    session: SessionDep,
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
        category=category,
        status=status,
        priority=priority,
        location=location,
        q=q,
        limit=limit,
        offset=offset,
    )
    return ComplaintPage(
        items=[ComplaintRead.model_validate(c) for c in items], total=total, limit=limit, offset=offset
    )


@router.get("/{complaint_id}", response_model=ComplaintRead, dependencies=[Admin])
def get_complaint(complaint_id: int, session: SessionDep):
    return svc.get_complaint(session, complaint_id)


@router.patch("/{complaint_id}/status", response_model=ComplaintRead, dependencies=[Admin])
def update_status(complaint_id: int, body: StatusUpdate, session: SessionDep):
    return svc.update_status(session, complaint_id, body.status, note=body.note, changed_by=body.changed_by)


@router.patch("/{complaint_id}/priority", response_model=ComplaintRead, dependencies=[Admin])
def update_priority(complaint_id: int, body: PriorityUpdate, session: SessionDep):
    """Admin override of the rule-based priority. A reason is required and logged."""
    return svc.update_priority(session, complaint_id, body.priority, reason=body.reason, changed_by=body.changed_by)


@router.get("/{complaint_id}/priority-history", response_model=list[PriorityEventRead], dependencies=[Admin])
def get_priority_history(complaint_id: int, session: SessionDep):
    return svc.get_priority_history(session, complaint_id)


@router.post("/{complaint_id}/escalation-draft", response_model=EscalationDraftOut, dependencies=[Admin])
def escalation_draft(complaint_id: int, session: SessionDep, body: EscalationDraftIn | None = None):
    """Generate a formal letter draft. Nothing is stored, emailed or submitted."""
    complaint = svc.get_complaint(session, complaint_id)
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


@router.get("/{complaint_id}/history", response_model=list[StatusEventRead], dependencies=[Admin])
def get_history(complaint_id: int, session: SessionDep):
    return svc.get_history(session, complaint_id)
