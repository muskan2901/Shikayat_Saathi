"""Admin-only helpers for the dashboard. Every route requires X-Admin-Pin."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlmodel import Session

from app.db import get_session
from app.authz import pin_principal
from app.deps import require_admin
from app.schemas import AdminSessionOut, ComplaintStats
from app.services import complaints as svc

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])

SessionDep = Annotated[Session, Depends(get_session)]


@router.get("/session", response_model=AdminSessionOut)
def check_session():
    """Validate a PIN without returning any citizen data. Used by the login screen."""
    return AdminSessionOut()


@router.get("/stats", response_model=ComplaintStats)
def stats(session: SessionDep):
    """Dashboard counts, computed from the complaints table. PIN-only = super admin (no scope limit)."""
    return ComplaintStats(**svc.stats(session, pin_principal()))
