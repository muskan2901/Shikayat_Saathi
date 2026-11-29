"""Officer follow-up engine (doc 02 §5.2, simplified for the MVP).

Every run:
1. Marks SLA breaches (sla_breached_at).
2. Opens one task per complaint for the most severe deadline trigger that holds
   (resolve_overdue > first_action_overdue > ack_overdue > no_update), plus `unassigned`. Event triggers
   (citizen_called_again, reopened) are opened by the code that sees the event.
3. Advances due tasks one ladder step: re-checks the condition first (officer already acted → satisfied),
   then reminds the step's people through the notifier, so every reminder is a timeline row with its real
   delivery status (logged_not_sent / not_sent / sent / failed).
Officer actions close tasks via recheck_complaint().
"""

import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import and_, or_
from sqlmodel import Session, col, select

from app.config import get_settings
from app.console_models import AppUser, ComplaintAssignee, FollowUpAttempt, FollowUpTask, GeoArea, GeoDistrict, Office, UserScope
from app.domain import IST, as_utc, utcnow
from app.models import Complaint
from app.national.departments import DEPARTMENTS, OPEN_STATUSES
from app.national.spoken import ticket_id_spoken
from app.phone import PhoneDecryptError, decrypt_phone
from app.services import notifier, routing

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Step:
    level: str  # assignee|office_head|state_admin|super_admin
    channels: tuple[str, ...]
    wait_minutes: int


LADDER = (
    Step("assignee", ("sms",), 60),
    Step("assignee", ("voice",), 120),
    Step("office_head", ("sms", "voice"), 240),
    Step("state_admin", ("sms",), 240),
    Step("super_admin", ("console",), 0),
)
LEVEL_RANK = {s.level: i for i, s in enumerate(LADDER)}
DEADLINE_FAMILY = ("resolve_overdue", "first_action_overdue", "ack_overdue", "no_update")  # most severe first
EVENT_TRIGGERS = ("citizen_called_again", "reopened")
TRIGGERS = (*DEADLINE_FAMILY, "unassigned", *EVENT_TRIGGERS)
QUIET_START, QUIET_END = 21, 8  # IST, voice reminders only

TRIGGER_TEXT = {
    "ack_overdue": ("has not been acknowledged in time", "अभी तक देखी नहीं गई है"),
    "first_action_overdue": ("has had no action yet", "पर अभी तक कोई कार्रवाई नहीं हुई है"),
    "resolve_overdue": ("is past its resolution deadline", "की समय-सीमा निकल चुकी है"),
    "no_update": ("has had no update for a long time", "पर काफ़ी समय से कोई अपडेट नहीं है"),
    "unassigned": ("has no officer assigned", "किसी अधिकारी को नहीं सौंपी गई है"),
    "citizen_called_again": ("- the citizen called again", "- नागरिक ने दोबारा फ़ोन किया है"),
    "reopened": ("was reopened by the citizen", "नागरिक ने दोबारा खोली है"),
}


def _now() -> datetime:
    return utcnow()


def condition_holds(trigger: str, c: Complaint, now: datetime, task: FollowUpTask | None = None) -> bool:
    if c.status not in OPEN_STATUSES:
        return False
    if trigger == "ack_overdue":
        return c.status == "new" and c.ack_due_at is not None and as_utc(c.ack_due_at) < now
    if trigger == "first_action_overdue":
        return (c.first_action_at is None and c.first_action_due_at is not None
                and as_utc(c.first_action_due_at) < now)
    if trigger == "resolve_overdue":
        return c.sla_due_at is not None and as_utc(c.sla_due_at) < now
    if trigger == "no_update":
        last = as_utc(c.last_officer_update_at or c.created_at)
        return last < now - timedelta(hours=get_settings().followup_stale_hours)
    if trigger == "unassigned":
        return c.primary_assignee_id is None
    if trigger in EVENT_TRIGGERS:
        opened = as_utc(task.opened_at) if task else now
        return c.last_officer_update_at is None or as_utc(c.last_officer_update_at) < opened
    return False


def _severest(c: Complaint, now: datetime) -> str | None:
    for t in DEADLINE_FAMILY:
        if condition_holds(t, c, now):
            return t
    return None


@dataclass
class RunSummary:
    breaches_marked: int = 0
    opened: int = 0
    satisfied: int = 0
    advanced: int = 0
    exhausted: int = 0
    attempts: int = 0
    attempt_status: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def mark_breaches(session: Session, now: datetime) -> int:
    rows = session.exec(select(Complaint).where(
        col(Complaint.sla_breached_at).is_(None), col(Complaint.sla_due_at).is_not(None),
        col(Complaint.sla_due_at) < now,
        or_(col(Complaint.terminal_at).is_(None), col(Complaint.terminal_at) > col(Complaint.sla_due_at)),
    )).all()
    for c in rows:
        c.sla_breached_at = c.sla_due_at
        session.add(c)
    return len(rows)


def _open_task(session: Session, c: Complaint, trigger: str, now: datetime, *, start_step: int = 0) -> FollowUpTask:
    task = FollowUpTask(complaint_id=c.id, trigger=trigger, status="open", current_step=start_step,  # type: ignore[arg-type]
                        opened_at=now, next_step_at=now)
    session.add(task)
    session.flush()
    return task


def open_event_task(session: Session, c: Complaint, trigger: str, now: datetime | None = None) -> FollowUpTask | None:
    """citizen_called_again / reopened: one open task per complaint and trigger; the scheduler sends it."""
    now = now or _now()
    existing = session.exec(select(FollowUpTask).where(
        FollowUpTask.complaint_id == c.id, FollowUpTask.trigger == trigger, FollowUpTask.status == "open")).first()
    if existing:
        return existing
    return _open_task(session, c, trigger, now)


def _close(session: Session, task: FollowUpTask, status: str, reason: str, now: datetime, summary: RunSummary | None = None) -> None:
    task.status, task.closed_reason, task.closed_at, task.next_step_at = status, reason[:300], now, None
    session.add(task)
    if summary is not None:
        if status == "satisfied":
            summary.satisfied += 1
        elif status == "exhausted":
            summary.exhausted += 1


def recheck_complaint(session: Session, c: Complaint, now: datetime | None = None, *, reason: str = "officer acted") -> int:
    """Close open tasks whose condition no longer holds (called after every officer action)."""
    now = now or _now()
    closed = 0
    for task in session.exec(select(FollowUpTask).where(FollowUpTask.complaint_id == c.id,
                                                       FollowUpTask.status == "open")).all():
        if not condition_holds(task.trigger, c, now, task):
            _close(session, task, "satisfied", reason, now)
            closed += 1
    return closed


def _open_tasks(session: Session, now: datetime, summary: RunSummary, limit: int) -> None:
    stale_cut = now - timedelta(hours=get_settings().followup_stale_hours)
    candidates = session.exec(select(Complaint).where(
        col(Complaint.status).in_(OPEN_STATUSES),
        or_(col(Complaint.ack_due_at) < now, col(Complaint.first_action_due_at) < now, col(Complaint.sla_due_at) < now,
            and_(col(Complaint.last_officer_update_at).is_(None), col(Complaint.created_at) < stale_cut),
            col(Complaint.last_officer_update_at) < stale_cut,
            and_(col(Complaint.primary_assignee_id).is_(None), col(Complaint.office_id).is_not(None))),
    ).order_by(col(Complaint.sla_due_at)).limit(limit)).all()
    if not candidates:
        return
    ids = [c.id for c in candidates]
    tasks = session.exec(select(FollowUpTask).where(col(FollowUpTask.complaint_id).in_(ids),
                                                    col(FollowUpTask.status).in_(("open", "exhausted")))).all()
    by_c: dict[int, list[FollowUpTask]] = {}
    for t in tasks:
        by_c.setdefault(t.complaint_id, []).append(t)
    for c in candidates:
        mine = by_c.get(c.id, [])  # type: ignore[arg-type]
        exhausted = {t.trigger for t in mine if t.status == "exhausted"}
        open_by_trigger = {t.trigger: t for t in mine if t.status == "open"}
        target = _severest(c, now)
        if target and target not in exhausted and target not in open_by_trigger:
            for t in DEADLINE_FAMILY:
                if t in open_by_trigger:
                    _close(session, open_by_trigger[t], "cancelled", f"superseded by {target}", now)
            _open_task(session, c, target, now)
            summary.opened += 1
        if (c.office_id is not None and condition_holds("unassigned", c, now) and "unassigned" not in exhausted
                and "unassigned" not in open_by_trigger):
            _open_task(session, c, "unassigned", now, start_step=LEVEL_RANK["office_head"])
            summary.opened += 1


def _targets(session: Session, c: Complaint, level: str) -> tuple[list[AppUser], list[AppUser]]:
    """(people to remind, people skipped because they can't open the complaint).

    Assignees outside the complaint's scope (e.g. an area officer on a complaint in another area, 07-ux-review
    B5) are never chased: they couldn't act on it. The rung then falls through to the next level."""
    if level == "assignee":
        ids = session.exec(select(ComplaintAssignee.user_id).where(
            ComplaintAssignee.complaint_id == c.id, col(ComplaintAssignee.active).is_(True))
            .order_by(col(ComplaintAssignee.role))).all()  # "lead" sorts before "support"
        users = [u for u in (session.get(AppUser, i) for i in ids) if u is not None and u.status == "active"]
        ok = [u for u in users if routing.covers(session, u, c)]
        skipped = [u for u in users if u not in ok]
        for u in skipped:
            log.warning("Follow-up for %s: skipped assignee %s (%s), who doesn't cover the complaint's area",
                        c.ticket_id, u.name, u.id)
        return ok, skipped
    if level == "office_head":
        office = session.get(Office, c.office_id) if c.office_id else None
        head = session.get(AppUser, office.head_user_id) if office and office.head_user_id else None
        return ([head] if head and head.status == "active" else []), []
    if level == "state_admin":
        rows = session.exec(select(AppUser).join(UserScope, col(UserScope.user_id) == col(AppUser.id)).where(
            AppUser.role == "dept_admin", AppUser.status == "active", UserScope.department_code == c.department_code,
            or_(UserScope.level == "national", and_(UserScope.level == "state", UserScope.state_code == c.state_code)),
        )).all()
        return list({u.id: u for u in rows}.values()), []
    return [], []


def _in_quiet_hours(now: datetime) -> bool:
    h = now.astimezone(IST).hour
    return h >= QUIET_START or h < QUIET_END


def _quiet_end(now: datetime) -> datetime:
    local = now.astimezone(IST)
    end = local.replace(hour=QUIET_END, minute=0, second=0, microsecond=0)
    if local.hour >= QUIET_END:
        end += timedelta(days=1)
    return end.astimezone(now.tzinfo)


def _officer_phone(user: AppUser) -> str | None:
    if not user.phone_enc:
        return None
    try:
        return decrypt_phone(user.phone_enc)
    except PhoneDecryptError:
        log.error("Couldn't decrypt the phone of officer %s; reminder recorded as not sent", user.id, exc_info=True)
        return None


def _area_name(session: Session, c: Complaint) -> str:
    if c.area_code:
        a = session.get(GeoArea, c.area_code)
        if a:
            return a.name_hi
    if c.district_code:
        d = session.get(GeoDistrict, c.district_code)
        if d:
            return d.name_hi
    return c.location[:60]


def _record(session: Session, task: FollowUpTask, c: Complaint, step: int, level: str, user: AppUser | None,
            channel: str, status: str, reason: str | None, now: datetime, summary: RunSummary,
            outbox_id: str | None = None, attempt_id: str | None = None, provider_call_id: str | None = None) -> None:
    att = FollowUpAttempt(task_id=task.id, complaint_id=c.id, step=step, level=level,  # type: ignore[arg-type]
                          target_user_id=user.id if user else None, target_name=user.name if user else None,
                          channel=channel, outbox_id=outbox_id, status=status, reason=reason,
                          provider_call_id=provider_call_id, at=now)
    if attempt_id:
        att.id = attempt_id
    session.add(att)
    summary.attempts += 1
    summary.attempt_status[status] = summary.attempt_status.get(status, 0) + 1


def _execute_step(session: Session, task: FollowUpTask, c: Complaint, now: datetime, summary: RunSummary) -> None:
    step = LADDER[task.current_step]
    if "voice" in step.channels and _in_quiet_hours(now) and c.priority != "critical":
        task.next_step_at = _quiet_end(now)  # voice reminders wait for 08:00 IST
        session.add(task)
        return
    dept = DEPARTMENTS.get(c.department_code or "")
    trig_en, trig_hi = TRIGGER_TEXT.get(task.trigger, ("needs attention", "पर ध्यान देने की ज़रूरत है"))
    if step.level == "super_admin":
        _record(session, task, c, task.current_step, step.level, None, "console", "console",
                f"Nobody acted after the full reminder ladder: flagged on the super-admin dashboard ({trig_en}).",
                now, summary)
    else:
        users, skipped = _targets(session, c, step.level)
        if not users:
            why = f"No {step.level.replace('_', ' ')} found for {c.ticket_id}; moved to the next rung."
            if skipped:
                names = ", ".join(u.name for u in skipped)
                why = (f"Not sent to {names}, who doesn't cover {c.ticket_id}'s area and so couldn't open it. "
                       "Moved to the next rung; the office head should re-assign it.")
            _record(session, task, c, task.current_step, step.level, None, "console", "not_sent", why, now, summary)
        for user in users:
            phone = _officer_phone(user)
            for channel in step.channels:
                if channel == "sms":
                    text = (f"Shikayat Saathi DEMO: {c.ticket_id} ({dept.name_en if dept else c.department_code}) "
                            f"{trig_en}. Please update it in the console.")
                    row = notifier.send_sms(session, complaint_id=c.id, audience="officer", to_phone=phone,
                                            template=f"officer_{task.trigger}", text=text, target_user_id=user.id,
                                            who=f"officer {user.name}")
                    _record(session, task, c, task.current_step, step.level, user, "sms", row.status, row.last_error,
                            now, summary, outbox_id=row.id)
                elif channel == "voice":
                    attempt_id = uuid.uuid4().hex
                    args = {
                        "ticket_id": c.ticket_id, "ticket_id_spoken": ticket_id_spoken(c.ticket_id),
                        "complaint_summary": (c.summary_en or c.description)[:160],
                        "area_name": _area_name(session, c), "overdue_text": f"शिकायत {trig_hi}",
                        "officer_id": user.id, "followup_attempt_id": attempt_id,
                    }
                    if phone and not notifier.voice_provider.missing_settings("officer_followup"):
                        args["action_token"] = notifier.new_action_token(
                            session, purpose="officer_ack", complaint_id=c.id, object_id=attempt_id,  # type: ignore[arg-type]
                            user_id=user.id, now=now)
                    row = notifier.place_voice(session, kind="officer_followup", complaint_id=c.id, audience="officer",
                                               to_phone=phone, name=user.name, custom_args=args,
                                               template=f"officer_{task.trigger}", target_user_id=user.id,
                                               text=f"Reminder call: {c.ticket_id} {trig_en}", who=f"officer {user.name}")
                    _record(session, task, c, task.current_step, step.level, user, "voice", row.status, row.last_error,
                            now, summary, outbox_id=row.id, attempt_id=attempt_id, provider_call_id=row.provider_call_id)
    task.current_step += 1
    summary.advanced += 1
    if task.current_step >= len(LADDER):
        _close(session, task, "exhausted", "reached the top of the ladder with no officer action", now, summary)
    else:
        task.next_step_at = now + timedelta(minutes=step.wait_minutes)
        session.add(task)


def run(session: Session, now: datetime | None = None) -> RunSummary:
    now = now or _now()
    limit = get_settings().followup_batch_limit
    summary = RunSummary()
    summary.breaches_marked = mark_breaches(session, now)
    _open_tasks(session, now, summary, limit)
    session.flush()
    due = session.exec(select(FollowUpTask).where(
        FollowUpTask.status == "open", col(FollowUpTask.next_step_at) <= now)
        .order_by(col(FollowUpTask.next_step_at)).limit(limit)).all()
    for task in due:
        c = session.get(Complaint, task.complaint_id)
        if c is None:
            _close(session, task, "cancelled", "complaint no longer exists", now, summary)
            continue
        if not condition_holds(task.trigger, c, now, task):
            _close(session, task, "satisfied", "condition no longer holds (officer acted)", now, summary)
            continue
        _execute_step(session, task, c, now, summary)
    session.commit()
    log.info("Follow-up run: %s", summary.to_dict())
    return summary


def snooze(session: Session, task_id: str | None, complaint: Complaint, minutes: int, now: datetime) -> None:
    """Push the open tasks of this complaint (or one task) out by `minutes` (officer said 'remind me later')."""
    q = select(FollowUpTask).where(FollowUpTask.complaint_id == complaint.id, FollowUpTask.status == "open")
    if task_id:
        q = q.where(FollowUpTask.id == task_id)
    for t in session.exec(q).all():
        t.next_step_at = now + timedelta(minutes=minutes)
        session.add(t)
