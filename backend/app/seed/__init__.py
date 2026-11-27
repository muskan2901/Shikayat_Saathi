"""Idempotent sample data. Each record has a stable seed_key; existing keys are skipped.

Timestamps are relative to "now" so the demo always looks recent and the cyber-fraud
24-hour rule behaves realistically.
"""

import json
from collections import deque
from datetime import timedelta
from pathlib import Path

from sqlmodel import Session, select

from app.domain import ALLOWED_TRANSITIONS, Status, utcnow
from app.models import Complaint
from app.schemas import ComplaintCreate
from app.services.complaints import create_complaint, update_status

SAMPLE_FILE = Path(__file__).with_name("sample_complaints.json")


def load_samples() -> list[dict]:
    return json.loads(SAMPLE_FILE.read_text(encoding="utf-8"))


def status_path(target: Status) -> list[Status]:
    """Shortest valid sequence of statuses from NEW to target (excluding NEW)."""
    prev: dict[Status, Status | None] = {Status.NEW: None}
    queue = deque([Status.NEW])
    while queue:
        cur = queue.popleft()
        if cur == target:
            break
        for nxt in sorted(ALLOWED_TRANSITIONS[cur]):
            if nxt not in prev:
                prev[nxt] = cur
                queue.append(nxt)
    if target not in prev:
        raise ValueError(f"No path from new to {target}")
    path: list[Status] = []
    node: Status | None = target
    while node is not None and node != Status.NEW:
        path.append(node)
        node = prev[node]
    return list(reversed(path))


def seed(session: Session) -> int:
    """Insert sample complaints that are not already present. Returns the number inserted."""
    existing = set(session.exec(select(Complaint.seed_key).where(Complaint.seed_key.is_not(None))).all())  # type: ignore[union-attr]
    now = utcnow()
    inserted = 0

    for s in load_samples():
        if s["seed_key"] in existing:
            continue
        created_at = now - timedelta(hours=s["hours_ago"])
        incident_at = (
            created_at - timedelta(hours=s["incident_hours_before_report"])
            if "incident_hours_before_report" in s
            else None
        )
        data = ComplaintCreate(
            category=s["category"],
            subcategory=s.get("subcategory"),
            description=s["description"],
            citizen_name=s["citizen_name"],
            phone=s.get("phone"),
            location=s["location"],
            ward=s.get("ward"),
            language=s["language"],
            incident_at=incident_at,
        )
        complaint = create_complaint(
            session, data, created_at=created_at, seed_key=s["seed_key"], created_by="seed"
        )

        # An explicit "path" wins over the shortest path (e.g. closed via resolved, not rejected).
        steps = [Status(p) for p in s["path"]] if "path" in s else status_path(Status(s["status"]))
        if steps and steps[-1] != Status(s["status"]):
            raise ValueError(f"{s['seed_key']}: path must end at status {s['status']}")
        notes = s.get("notes", {})
        for i, step in enumerate(steps, start=1):
            at = created_at + (now - created_at) * i / (len(steps) + 1)
            update_status(
                session, complaint.id, step, note=notes.get(step.value), changed_by="admin (sample)", at=at  # type: ignore[arg-type]
            )
        inserted += 1

    return inserted
