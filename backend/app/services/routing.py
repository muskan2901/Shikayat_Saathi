"""Routing (department + geography → office), SLA deadlines and auto-assignment (doc 02 §2, §5.1–5.2)."""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlmodel import Session, col, func, select

from app.authz import Principal, principal_for
from app.console_models import AppUser, AssignmentEvent, ComplaintAssignee, GeoArea, Office, UserScope
from app.domain import as_utc, utcnow
from app.models import Complaint
from app.national.departments import DEADLINES_BY_PRIORITY, DEPARTMENTS, OPEN_STATUSES

log = logging.getLogger(__name__)


def resolve_office(session: Session, department: str | None, state: int | None, district: int | None,
                   area: int | None) -> tuple[Office | None, str]:
    """Walk area → district → state → national; first active office wins. Else the general queue."""
    if not department or department == "general" or department not in DEPARTMENTS:
        return None, "general_queue"
    base = select(Office).where(Office.department_code == department, col(Office.active).is_(True))
    if area is not None:
        area_codes = [area]
        parent = session.exec(select(GeoArea.parent_area_code).where(GeoArea.lgd_code == area)).first()
        if parent:
            area_codes.append(parent)
        for code in area_codes:
            o = session.exec(base.where(Office.level == "area", Office.area_code == code)).first()
            if o:
                return o, "area"
    if district is not None:
        o = session.exec(base.where(Office.level == "district", Office.district_code == district)).first()
        if o:
            return o, "district"
    if state is not None:
        o = session.exec(base.where(Office.level == "state", Office.state_code == state)).first()
        if o:
            return o, "state"
    o = session.exec(base.where(Office.level == "national")).first()
    if o:
        return o, "national"
    return None, "general_queue"


@dataclass
class Deadlines:
    ack_due_at: datetime
    first_action_due_at: datetime
    sla_due_at: datetime
    resolve_hours: int


def compute_deadlines(department: str | None, subcategory: str | None, priority: str, created_at: datetime,
                      office: Office | None = None) -> Deadlines:
    dept = DEPARTMENTS.get(department or "") or DEPARTMENTS["general"]
    policy = (office.sla_policy if office and office.sla_policy else {}) or {}
    sub = dept.sub_by_code.get(subcategory or "")
    resolve = (policy.get("by_subcategory", {}).get(subcategory or "")
               or (sub.sla_hours if sub else None)
               or policy.get("default_hours")
               or dept.default_sla_hours)
    by_p = {**DEADLINES_BY_PRIORITY.get(priority, DEADLINES_BY_PRIORITY["medium"]),
            **policy.get("by_priority", {}).get(priority, {})}
    if by_p.get("resolve_cap"):
        resolve = min(resolve, int(by_p["resolve_cap"]))
    first = min(int(by_p["first_action"]), resolve)
    ack = min(int(by_p["ack"]), first)
    created = as_utc(created_at)
    return Deadlines(created + timedelta(hours=ack), created + timedelta(hours=first),
                     created + timedelta(hours=resolve), int(resolve))


def open_load(session: Session, user_ids: list[str]) -> dict[str, int]:
    if not user_ids:
        return {}
    rows = session.exec(
        select(Complaint.primary_assignee_id, func.count())
        .where(col(Complaint.primary_assignee_id).in_(user_ids), col(Complaint.status).in_(OPEN_STATUSES))
        .group_by(Complaint.primary_assignee_id)
    ).all()
    counts = {u: 0 for u in user_ids}
    counts.update({u: n for u, n in rows if u})
    return counts


def _available(user: AppUser, now: datetime) -> bool:
    if user.status != "active":
        return False
    return not (user.on_leave_until and as_utc(user.on_leave_until) > now)


def add_assignee(session: Session, complaint: Complaint, user: AppUser, role: str, *, reason: str,
                 by_kind: str, actor_user_id: str | None, actor_name: str, at: datetime) -> None:
    existing = session.exec(select(ComplaintAssignee).where(
        ComplaintAssignee.complaint_id == complaint.id, ComplaintAssignee.user_id == user.id)).first()
    if role == "lead":
        for a in session.exec(select(ComplaintAssignee).where(
                ComplaintAssignee.complaint_id == complaint.id, ComplaintAssignee.role == "lead",
                col(ComplaintAssignee.active).is_(True))).all():
            if a.user_id != user.id:
                a.role = "support"
                session.add(a)
        complaint.primary_assignee_id = user.id
        session.add(complaint)
    if existing:
        existing.role, existing.active, existing.reason = role, True, reason
        existing.assigned_at, existing.assigned_by_kind = at, by_kind
        session.add(existing)
    else:
        session.add(ComplaintAssignee(complaint_id=complaint.id, user_id=user.id, role=role, active=True,  # type: ignore[arg-type]
                                      assigned_at=at, assigned_by_kind=by_kind, reason=reason))
    session.add(AssignmentEvent(
        complaint_id=complaint.id, user_id=user.id, user_name=user.name,  # type: ignore[arg-type]
        action="lead_changed" if role == "lead" else "added", role=role, reason=reason,
        actor_user_id=actor_user_id, actor_name=actor_name, created_at=at))


def covers(session: Session, user: AppUser, complaint: Complaint,
           cache: dict[str, Principal] | None = None) -> bool:
    """True when `user` can open `complaint` (the same rule as the console's scope filter)."""
    if cache is None:
        return principal_for(session, user).covers(complaint)
    if user.id not in cache:
        cache[user.id] = principal_for(session, user)
    return cache[user.id].covers(complaint)


def auto_assign(session: Session, complaint: Complaint, office: Office | None, now: datetime,
                cache: dict[str, Principal] | None = None) -> str | None:
    """Area-mapped officer → least-loaded officer in the office → office head. Returns the reason text.

    Only officers whose scope covers the complaint are candidates: an officer limited to some areas is never
    picked for a complaint in another area of the same office (he couldn't open it, 07-ux-review B5).
    """
    if office is None:
        return None
    officers = [u for u in session.exec(select(AppUser).where(
        AppUser.office_id == office.id, AppUser.role == "officer")).all() if _available(u, now)]
    head = session.get(AppUser, office.head_user_id) if office.head_user_id else None
    pool = [u for u in officers if (head is None or u.id != head.id) and covers(session, u, complaint, cache)]
    head_ok = head is not None and _available(head, now) and covers(session, head, complaint, cache)
    area_name = None
    lead: AppUser | None = None
    reason = ""
    if pool:
        mapped: list[AppUser] = []
        if complaint.area_code is not None:
            mapped_ids = set(session.exec(select(UserScope.user_id).where(
                col(UserScope.user_id).in_([u.id for u in pool]), UserScope.level == "area",
                UserScope.area_code == complaint.area_code)).all())
            mapped = [u for u in pool if u.id in mapped_ids]
            area = session.get(GeoArea, complaint.area_code)
            area_name = area.name_en if area else None
        candidates = mapped or pool
        load = open_load(session, [u.id for u in candidates])
        lead = sorted(candidates, key=lambda u: (load[u.id], u.name))[0]
        if mapped:
            reason = f"Auto-assigned: {area_name} area officer, lowest open load ({load[lead.id]})"
        else:
            reason = f"Auto-assigned: lowest open load in {office.name_en} ({load[lead.id]})"
    elif head_ok:
        lead = head
        reason = "Assigned to head: no officer covering this area"
    if lead is None:
        log.info("No officer covering complaint %s in office %s is available; left in the office queue",
                 complaint.ticket_id, office.id)
        return None
    add_assignee(session, complaint, lead, "lead", reason=reason, by_kind="rule", actor_user_id=None,
                 actor_name="system", at=now)
    if complaint.priority == "critical" and head_ok and head is not None and head.id != lead.id:
        add_assignee(session, complaint, head, "support", reason="Critical complaint: office head added",
                     by_kind="rule", actor_user_id=None, actor_name="system", at=now)
    return reason


def repair_out_of_scope_assignments(session: Session, now: datetime | None = None) -> dict[str, int]:
    """Drop every active assignment whose officer can't open the complaint, then re-run auto-assignment.

    Idempotent: a second run finds nothing. Fixes rows created before auto_assign checked scope (07-ux-review
    B5). Every removal is an assignment_event (timeline) with the reason. The caller commits.
    """
    now = now or utcnow()
    cache: dict[str, Principal] = {}
    users = {u.id: u for u in session.exec(select(AppUser)).all()}
    counts = {"checked": 0, "removed": 0, "reassigned": 0, "left_unassigned": 0}
    lost_lead: dict[int, Complaint] = {}
    rows = session.exec(select(ComplaintAssignee, Complaint).join(
        Complaint, col(Complaint.id) == col(ComplaintAssignee.complaint_id)).where(
        col(ComplaintAssignee.active).is_(True))).all()
    for a, c in rows:
        counts["checked"] += 1
        user = users.get(a.user_id)
        if user is not None and covers(session, user, c, cache):
            continue
        name = user.name if user else a.user_id
        a.active = False
        session.add(a)
        session.add(AssignmentEvent(
            complaint_id=c.id, user_id=a.user_id, user_name=user.name if user else None,  # type: ignore[arg-type]
            action="removed", role=a.role, actor_name="system", created_at=now,
            reason=f"Removed: {name} doesn't cover this complaint's area, so they couldn't open it (scope repair)"))
        counts["removed"] += 1
        if c.primary_assignee_id == a.user_id:
            c.primary_assignee_id = None
            session.add(c)
            lost_lead[c.id] = c  # type: ignore[index]
    # A primary assignee without an active row (legacy data) is checked too.
    for c in session.exec(select(Complaint).where(col(Complaint.primary_assignee_id).is_not(None))).all():
        user = users.get(c.primary_assignee_id or "")
        if user is None or not covers(session, user, c, cache):
            c.primary_assignee_id = None
            session.add(c)
            lost_lead[c.id] = c  # type: ignore[index]
    session.flush()
    for c in lost_lead.values():
        office = session.get(Office, c.office_id) if c.office_id else None
        if auto_assign(session, c, office, now, cache):
            counts["reassigned"] += 1
        else:
            counts["left_unassigned"] += 1
    session.flush()
    if counts["removed"]:
        log.warning("Scope repair: removed %s out-of-scope assignment(s) (%s complaint(s) re-assigned, %s left "
                    "unassigned) out of %s checked", counts["removed"], counts["reassigned"],
                    counts["left_unassigned"], counts["checked"])
    return counts
