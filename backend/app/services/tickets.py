"""Simulated ticket IDs: SIM-SS-YYYYMMDD-XXXX.

The date is the India (IST) calendar date of creation. XXXX is a per-day sequence starting at 0001.
It grows past 4 digits instead of wrapping if a day ever exceeds 9999 tickets.
Uniqueness is enforced by a unique index; callers retry on collision.
"""

import re
from datetime import datetime

from sqlmodel import Session, col, select

from app.domain import IST
from app.models import Complaint

TICKET_RE = re.compile(r"^SIM-SS-\d{8}-\d{4,}$")


def ticket_prefix(at: datetime) -> str:
    return f"SIM-SS-{at.astimezone(IST):%Y%m%d}-"


def next_ticket_id(session: Session, at: datetime) -> str:
    prefix = ticket_prefix(at)
    existing = session.exec(
        select(Complaint.ticket_id).where(col(Complaint.ticket_id).startswith(prefix))
    ).all()
    highest = max((int(t[len(prefix):]) for t in existing), default=0)
    return f"{prefix}{highest + 1:04d}"
