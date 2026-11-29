"""Dashboard aggregates (docs/plan/03 §3). Every query starts from console.where_for(), i.e. the scope filter.

MVP: computed live from the complaint table (SQL group-bys, plus small Python passes for medians and the
end-of-day breached series). At national scale these read the rollup table described in doc 02 §7.
"""

from collections import defaultdict
from datetime import UTC, datetime, time, timedelta
from statistics import median

from sqlalchemy import and_, case, literal, or_
from sqlmodel import Session, col, func, select

from app.authz import Principal
from app.console_models import (
    AppUser, FollowUpAttempt, FollowUpTask, GeoArea, GeoDistrict, GeoState, NotificationOutbox, Office,
)
from app.domain import IST, Priority, Status, as_utc, utcnow
from app.models import Complaint
from app.national.departments import DEPARTMENTS, OPEN_STATUSES, subcategory_label
from app.services import notifier, voice_provider
from app.services.console import SOURCES, Filters, date_clauses, where_for

DIMS = ("state", "district", "area", "department", "status", "priority", "office", "language", "source",
        "subcategory", "routing_level")
MIN_COUNT = 30  # rows with fewer complaints than this are "too few to rate" and never ranked by rate (03 §3.2)
MIN_FOLLOWUPS = 20  # office leaderboard minimum (03 §3.8)
RANKS = ("count", "rate", "total")
SLA_FACETS = ("breached", "due_soon", "due_today", "on_track", "met", "missed")


def _period(f: Filters, now: datetime) -> tuple[datetime, datetime]:
    if f.date_from or f.date_to:
        start = datetime.combine(f.date_from or (now.astimezone(IST).date() - timedelta(days=29)), time.min, tzinfo=IST)
        end = datetime.combine((f.date_to or now.astimezone(IST).date()) + timedelta(days=1), time.min, tzinfo=IST)
        return start.astimezone(UTC), min(end.astimezone(UTC), now)
    return now - timedelta(days=30), now


def _no_dates(f: Filters) -> Filters:
    g = Filters(**{**f.__dict__})
    g.date_from = g.date_to = None
    return g


def _in_period(f: Filters):
    """1 when the row is inside the from/to window (on the chosen date field), else 0; always 1 with no window.
    Lets one query return both the period numbers and the live (no date window) numbers."""
    clauses = date_clauses(f)
    return case((and_(*clauses), 1), else_=0) if clauses else literal(1)


def _period_or_open(principal: Principal, f: Filters, now: datetime) -> list:
    """WHERE for queries that return both period and live numbers: every filter except the date window, limited
    to rows that are in the window or still open (live numbers only need open rows)."""
    w = where_for(principal, _no_dates(f), now)
    clauses = date_clauses(f)
    if clauses:
        w.append(or_(and_(*clauses), col(Complaint.status).in_(OPEN_STATUSES)))
    return w


def _live_open(session: Session, principal: Principal, f: Filters, now: datetime, *cols) -> dict | None:
    """Live (no date window) open and open-breached counts per group key. None when no window is set: then the
    period numbers already are the live ones, so no second query is run."""
    if not date_clauses(f):
        return None
    rows = session.exec(select(*cols, func.count(), func.sum(case((col(Complaint.sla_due_at) < now, 1), else_=0)))
                        .where(*where_for(principal, _no_dates(f), now), col(Complaint.status).in_(OPEN_STATUSES))
                        .group_by(*cols)).all()
    return {tuple(r[:-2]): (r[-2], r[-1] or 0) for r in rows}


def _sla_bucket(now: datetime):
    """One label per row: breached | due_today | due_soon_only | on_track (open) or met | missed (closed)."""
    due = col(Complaint.sla_due_at)
    is_open = col(Complaint.status).in_(OPEN_STATUSES)
    ist_midnight = datetime.combine(now.astimezone(IST).date() + timedelta(days=1), time.min, tzinfo=IST).astimezone(UTC)
    return case((and_(is_open, due < now), "breached"), (and_(is_open, due < ist_midnight), "due_today"),
                (and_(is_open, due < now + timedelta(hours=24)), "due_soon_only"), (is_open, "on_track"),
                (col(Complaint.sla_breached_at).is_(None), "met"), else_="missed")


def _rank_rows(items: list[dict], rank: str, *, rate, count, total) -> list[dict]:
    """count: most open-breached (live) first. rate: rows with enough complaints by rate (worst first), then the
    "too few to rate" rows by count, never by rate. total: biggest first."""
    if rank == "rate":
        rated = sorted((i for i in items if not i["too_few_to_rate"]), key=lambda i: (-(rate(i) or 0), -count(i)))
        small = sorted((i for i in items if i["too_few_to_rate"]), key=lambda i: (-count(i), -total(i)))
        return rated + small
    if rank == "total":
        return sorted(items, key=lambda i: (-total(i), -count(i)))
    return sorted(items, key=lambda i: (-count(i), -total(i)))


def _breached_open(now: datetime):
    return and_(col(Complaint.status).in_(OPEN_STATUSES), col(Complaint.sla_due_at) < now)


def _breach_in_period(now: datetime):
    """resolved after due, or still open past due."""
    return or_(and_(col(Complaint.resolved_at).is_not(None), col(Complaint.resolved_at) > col(Complaint.sla_due_at)),
               _breached_open(now))


def _count(session: Session, where: list) -> int:
    return session.exec(select(func.count()).select_from(Complaint).where(*where)).one()


def _cohort(session: Session, base: list, start: datetime, end: datetime, now: datetime) -> dict:
    w = [*base, col(Complaint.created_at) >= start, col(Complaint.created_at) < end]
    created = _count(session, w)
    breached = _count(session, [*w, _breach_in_period(now)])
    resolved = _count(session, [*w, col(Complaint.status).in_(("resolved", "closed"))])
    rejected = _count(session, [*w, col(Complaint.status) == "rejected"])
    durations = [((as_utc(r) - as_utc(c)) / timedelta(hours=1)) for c, r in session.exec(
        select(Complaint.created_at, Complaint.resolved_at).where(
            *base, col(Complaint.resolved_at) >= start, col(Complaint.resolved_at) < end)).all()]
    durations.sort()
    return {
        "created": created,
        "breach_rate": round(breached / created, 4) if created else None,
        "resolution_rate": round(resolved / created, 4) if created else None,
        "rejection_rate": round(rejected / created, 4) if created else None,
        "median_resolution_hours": round(median(durations), 1) if durations else None,
        "p90_resolution_hours": round(durations[int(0.9 * (len(durations) - 1))], 1) if durations else None,
        "resolved_count": len(durations),
    }


def _callbacks(session: Session, base_ids_where: list, start: datetime, end: datetime) -> dict:
    ids = select(Complaint.id).where(*base_ids_where)
    rows = session.exec(select(NotificationOutbox.status, NotificationOutbox.outcome, NotificationOutbox.simulated).where(
        NotificationOutbox.channel == "citizen_update", col(NotificationOutbox.complaint_id).in_(ids),
        col(NotificationOutbox.created_at) >= start, col(NotificationOutbox.created_at) < end)).all()
    due = len(rows)
    ok = sum(1 for _, outcome, _ in rows if outcome == "connected_and_delivered")
    return {"attempts_due": due, "connected_and_delivered": ok,
            "success_rate": round(ok / due, 4) if due else None,
            "by_status": _tally(r[0] for r in rows),
            "simulated_rows": sum(1 for r in rows if r[2])}


def _tally(values) -> dict:
    out: dict = defaultdict(int)
    for v in values:
        out[v or "unknown"] += 1
    return dict(out)


def summary(session: Session, principal: Principal, f: Filters) -> dict:
    now = utcnow()
    start, end = _period(f, now)
    span = end - start
    nodate = where_for(principal, _no_dates(f), now)
    open_now = _count(session, [*nodate, col(Complaint.status).in_(OPEN_STATUSES)])
    week_ago = now - timedelta(days=7)
    open_week_ago = _count(session, [*nodate, col(Complaint.created_at) <= week_ago,
                                     or_(col(Complaint.terminal_at).is_(None), col(Complaint.terminal_at) > week_ago)])
    today0 = datetime.combine(now.astimezone(IST).date(), time.min, tzinfo=IST).astimezone(UTC)
    new_today = _count(session, [*nodate, col(Complaint.created_at) >= today0])
    new_same_day_last_week = _count(session, [*nodate, col(Complaint.created_at) >= today0 - timedelta(days=7),
                                              col(Complaint.created_at) < now - timedelta(days=7)])
    breached = _count(session, [*nodate, _breached_open(now)])
    cur, prev = _cohort(session, nodate, start, end, now), _cohort(session, nodate, start - span, start, now)
    spark = trend(session, principal, f, days=30)["series"]
    cb_cur = _callbacks(session, nodate, start, end)
    cb_prev = _callbacks(session, nodate, start - span, start)

    def delta(a, b):
        return None if a is None or b is None else round(a - b, 4)

    return {
        "period": {"from": start.isoformat(), "to": end.isoformat()},
        "kpis": {
            "open": {"value": open_now, "previous": open_week_ago, "delta": open_now - open_week_ago,
                     "compare": "same moment 7 days ago", "better_when": "lower"},
            "new_today": {"value": new_today, "previous": new_same_day_last_week,
                          "delta": new_today - new_same_day_last_week,
                          "compare": "same weekday last week, up to this hour"},
            "sla_breached": {"value": breached, "breach_rate": cur["breach_rate"], "previous_breach_rate":
                             prev["breach_rate"], "delta_pp": delta(cur["breach_rate"], prev["breach_rate"]),
                             "better_when": "lower"},
            "median_resolution_hours": {"value": cur["median_resolution_hours"],
                                        "p90": cur["p90_resolution_hours"],
                                        "previous": prev["median_resolution_hours"],
                                        "resolved_count": cur["resolved_count"], "better_when": "lower"},
            "callback_success": {"value": cb_cur["success_rate"], "previous": cb_prev["success_rate"],
                                 "delta_pp": delta(cb_cur["success_rate"], cb_prev["success_rate"]), **cb_cur},
            "resolution_rate": {"value": cur["resolution_rate"], "previous": prev["resolution_rate"],
                                "delta_pp": delta(cur["resolution_rate"], prev["resolution_rate"]),
                                "rejection_rate": cur["rejection_rate"], "better_when": "higher"},
            "created_in_period": {"value": cur["created"], "previous": prev["created"]},
        },
        "sparkline": [{"day": p["day"], "created": p["created"], "resolved": p["resolved"]} for p in spark],
        "simulated": True,
    }


def _labels(session: Session, dim: str, keys: list) -> dict:
    if dim == "state":
        return {s.lgd_code: (s.name_en, s.name_hi) for s in session.exec(select(GeoState)).all()}
    if dim == "district":
        return {d.lgd_code: (d.name_en, d.name_hi) for d in session.exec(select(GeoDistrict)).all()}
    if dim == "area":
        return {a.lgd_code: (a.name_en, a.name_hi) for a in session.exec(select(GeoArea)).all()}
    if dim == "office":
        ids = [k for k in keys if k is not None]
        return {o.id: (o.name_en, o.name_hi) for o in session.exec(select(Office).where(col(Office.id).in_(ids))).all()} if ids else {}
    if dim == "department":
        return {d.code: (d.name_en, d.name_hi) for d in DEPARTMENTS.values()}
    return {}


_DIM_COLUMN = {
    "state": Complaint.state_code, "district": Complaint.district_code, "area": Complaint.area_code,
    "department": Complaint.department_code, "status": Complaint.status, "priority": Complaint.priority,
    "office": Complaint.office_id, "language": Complaint.language_code, "subcategory": Complaint.subcategory,
    "routing_level": Complaint.routing_level,
}


def _dim_col(dim: str):
    if dim == "source":
        return func.coalesce(col(Complaint.source), "web")
    return col(_DIM_COLUMN[dim])


def by(session: Session, principal: Principal, f: Filters, dim: str, *, rank: str = "total",
       min_count: int = MIN_COUNT, live: bool = False) -> dict:
    """Breakdown by one dimension. total / open / breached_open / resolved / breach_rate count the complaints
    in the from/to window (= the queue with the same from/to). With live=True each row also has `open_now` /
    `breached_open_now` with no date window (= the queue's status=open… / sla=breached without from/to)."""
    now = utcnow()
    want_live = live
    w = where_for(principal, f, now)
    c = _dim_col(dim)
    is_open = case((col(Complaint.status).in_(OPEN_STATUSES), 1), else_=0)
    is_breached_open = case((_breached_open(now), 1), else_=0)
    is_breach = case((_breach_in_period(now), 1), else_=0)
    is_resolved = case((col(Complaint.status).in_(("resolved", "closed")), 1), else_=0)
    rows = session.exec(select(c, func.count(), func.sum(is_open), func.sum(is_breached_open), func.sum(is_breach),
                               func.sum(is_resolved)).where(*w).group_by(c)).all()
    live = _live_open(session, principal, f, now, c) if want_live else None
    keys = [r[0] for r in rows]
    if live is not None:
        seen = set(keys)
        rows = [*rows, *[(k[0], 0, 0, 0, 0, 0) for k in live if k[0] not in seen]]
    labels = _labels(session, dim, [r[0] for r in rows])
    items = []
    for key, total, open_, b_open, breach, resolved in rows:
        open_now, b_now = (live.get((key,), (0, 0)) if live is not None else (open_ or 0, b_open or 0))
        key = getattr(key, "value", key)
        en, hi = labels.get(key, (str(key) if key is not None else "Unmapped", str(key) if key is not None else "अज्ञात"))
        if dim == "subcategory":
            en = subcategory_label(None, key) or "Unspecified"
        item = {"key": key, "label_en": en, "label_hi": hi, "total": total, "open": open_ or 0,
                "breached_open": b_open or 0, "resolved": resolved or 0,
                "breach_rate": round((breach or 0) / total, 4) if total else None,
                "too_few_to_rate": total < min_count}
        if want_live:
            item.update(open_now=open_now, breached_open_now=b_now)
        items.append(item)
    items = _rank_rows(items, rank, rate=lambda i: i["breach_rate"], count=lambda i: i["breached_open"],
                       total=lambda i: i["total"])
    return {"dim": dim, "rank": rank, "min_count": min_count, "live": want_live, "items": items, "simulated": True}


def matrix(session: Session, principal: Principal, f: Filters, rows_dim: str = "state", *, rank: str = "count",
           min_count: int = MIN_COUNT, live: bool = False) -> dict:
    """Department × state/district heat table over the from/to window. Rows rank by open-breached count
    (rank=count, default); rank=rate ranks only rows with at least `min_count` complaints by breach rate, the
    "too few to rate" rows follow by count. live=True adds open_now / breached_open_now (no date window)."""
    now = utcnow()
    want_live = live
    w = where_for(principal, f, now)
    r = _dim_col(rows_dim)
    dept_c = col(Complaint.department_code)
    is_breach = case((_breach_in_period(now), 1), else_=0)
    is_breached_open = case((_breached_open(now), 1), else_=0)
    is_open = case((col(Complaint.status).in_(OPEN_STATUSES), 1), else_=0)
    data = session.exec(select(r, dept_c, func.count(), func.sum(is_breach), func.sum(is_open),
                               func.sum(is_breached_open)).where(*w).group_by(r, dept_c)).all()
    live = _live_open(session, principal, f, now, r, dept_c) if want_live else None
    if live is not None:
        seen = {(d[0], d[1]) for d in data}
        data = [*data, *[(k[0], k[1], 0, 0, 0, 0) for k in live if k not in seen]]
    labels = _labels(session, rows_dim, [d[0] for d in data])
    rows: dict = {}
    for key, dept, total, breach, open_, b_open_p in data:
        open_now, b_now = (live.get((key, dept), (0, 0)) if live is not None else (open_ or 0, b_open_p or 0))
        en, hi = labels.get(key, ("Unmapped", "अज्ञात"))
        row = rows.setdefault(key, {"key": key, "label_en": en, "label_hi": hi, "cells": {},
                                    "total": {"total": 0, "breached": 0, "open": 0, "breached_open": 0,
                                              "open_now": 0, "breached_open_now": 0}})
        row["cells"][dept or "unknown"] = {"total": total, "open": open_ or 0, "breached_open": b_open_p or 0,
                                           "breach_rate": round((breach or 0) / total, 4) if total else None,
                                           "too_few_to_rate": total < min_count,
                                           "open_now": open_now, "breached_open_now": b_now}
        t = row["total"]
        t["total"] += total
        t["breached"] += breach or 0
        t["open"] += open_ or 0
        t["breached_open"] += b_open_p or 0
        t["open_now"] += open_now
        t["breached_open_now"] += b_now
    out = []
    for row in rows.values():
        t = row["total"]
        t["breach_rate"] = round(t["breached"] / t["total"], 4) if t["total"] else None
        row["too_few_to_rate"] = t["total"] < min_count
        out.append(row)
    if not want_live:
        for row in out:
            row["total"].pop("open_now"), row["total"].pop("breached_open_now")
            for cell in row["cells"].values():
                cell.pop("open_now"), cell.pop("breached_open_now")
    out = _rank_rows(out, rank, rate=lambda x: x["total"]["breach_rate"], count=lambda x: x["total"]["breached_open"],
                     total=lambda x: x["total"]["total"])
    return {"rows_dim": rows_dim, "rank": rank, "min_count": min_count, "live": want_live,
            "columns": list(DEPARTMENTS.keys()),
            "rows": out, "simulated": True}


def trend(session: Session, principal: Principal, f: Filters, days: int = 30, dim: str | None = None) -> dict:
    now = utcnow()
    today = now.astimezone(IST).date()
    first = today - timedelta(days=days - 1)
    start = datetime.combine(first, time.min, tzinfo=IST).astimezone(UTC)
    w = where_for(principal, _no_dates(f), now)
    rows = session.exec(select(Complaint.created_at, Complaint.resolved_at, Complaint.sla_due_at, Complaint.terminal_at,
                               Complaint.department_code).where(
        *w, or_(col(Complaint.created_at) >= start, col(Complaint.terminal_at).is_(None),
                col(Complaint.terminal_at) >= start))).all()
    day_list = [first + timedelta(days=i) for i in range(days)]
    series = {d: {"day": d.isoformat(), "created": 0, "resolved": 0, "breached_open_eod": 0} for d in day_list}
    by_dim: dict = defaultdict(lambda: defaultdict(int))
    for created, resolved, due, terminal, dept in rows:
        cd = as_utc(created).astimezone(IST).date()
        if cd in series:
            series[cd]["created"] += 1
            if dim == "department":
                by_dim[dept or "unknown"][cd.isoformat()] += 1
        if resolved is not None:
            rd = as_utc(resolved).astimezone(IST).date()
            if rd in series:
                series[rd]["resolved"] += 1
        if due is not None:
            due_u = as_utc(due)
            for d in day_list:
                eod = min(datetime.combine(d + timedelta(days=1), time.min, tzinfo=IST).astimezone(UTC), now)
                if as_utc(created) <= eod and due_u < eod and (terminal is None or as_utc(terminal) > eod):
                    series[d]["breached_open_eod"] += 1
    out = {"days": days, "series": list(series.values()), "simulated": True}
    if dim == "department":
        out["by_department"] = {k: [{"day": d.isoformat(), "created": v.get(d.isoformat(), 0)} for d in day_list]
                                for k, v in by_dim.items()}
    return out


def top_subcategories(session: Session, principal: Principal, f: Filters, limit: int = 10) -> dict:
    now = utcnow()
    start, end = _period(f, now)
    span = end - start
    base = where_for(principal, _no_dates(f), now)
    key = (Complaint.department_code, Complaint.subcategory)

    def counts(a: datetime, b: datetime) -> dict:
        return {(d, s): n for d, s, n in session.exec(select(*key, func.count()).where(
            *base, col(Complaint.created_at) >= a, col(Complaint.created_at) < b).group_by(*key)).all()}

    cur, prev = counts(start, end), counts(start - span, start)
    week = counts(now - timedelta(days=7), now)
    week_prev = counts(now - timedelta(days=14), now - timedelta(days=7))
    items = []
    for (d, s), n in sorted(cur.items(), key=lambda kv: -kv[1])[:limit]:
        p = prev.get((d, s), 0)
        wk, wp = week.get((d, s), 0), week_prev.get((d, s), 0)
        dept = DEPARTMENTS.get(d or "")
        items.append({"department": d, "department_label": dept.name_en if dept else d, "subcategory": s,
                      "label_en": subcategory_label(d, s) or "Unspecified", "label_hi": subcategory_label(d, s, "hi"),
                      "count": n, "previous": p, "change_pct": round((n - p) / p * 100, 1) if p else None,
                      "rising": wk >= 20 and (wp == 0 or wk > wp * 1.5)})
    return {"items": items, "simulated": True}


def offices(session: Session, principal: Principal, f: Filters, *, rank: str = "count", limit: int = 10,
            min_count: int = MIN_COUNT) -> dict:
    """Offices needing attention (03 §3.6).

    `live`: right now, not limited to the period: open, open_breached (= the queue `office_id=…&sla=breached`
    with no date range), oldest/median overdue hours and the oldest overdue complaint with its assignee.
    `period`: complaints filed in the from/to window: created, breached (resolved late or still open past due)
    and breach_rate, with too_few_to_rate below `min_count`. `owner` is the office head.
    rank=count (default) sorts by live open_breached; rank=rate ranks only offices with ≥ min_count complaints
    in the period by breach rate, the rest follow by count.
    """
    now = utcnow()
    w = [*_period_or_open(principal, f, now), col(Complaint.office_id).is_not(None)]
    p = _in_period(f)
    is_open = col(Complaint.status).in_(OPEN_STATUSES)
    agg = {oid: {"created": created or 0, "breached": breached or 0, "open": open_ or 0}
           for oid, created, breached, open_ in session.exec(select(
               Complaint.office_id, func.sum(p), func.sum(case((_breach_in_period(now), p), else_=0)),
               func.sum(case((is_open, 1), else_=0))).where(*w).group_by(Complaint.office_id)).all()}
    overdue: dict = defaultdict(list)
    for oid, tid, due, assignee in session.exec(select(
            Complaint.office_id, Complaint.ticket_id, Complaint.sla_due_at, Complaint.primary_assignee_id).where(
            *w, _breached_open(now))).all():
        overdue[oid].append(((now - as_utc(due)) / timedelta(hours=1), tid, assignee))
    ids = [oid for oid, a in agg.items() if a["created"] or overdue.get(oid)]
    office_rows = {o.id: o for o in session.exec(select(Office).where(col(Office.id).in_(ids))).all()} if ids else {}
    user_ids = {o.head_user_id for o in office_rows.values() if o.head_user_id}
    oldest = {oid: max(rows) for oid, rows in overdue.items()}
    user_ids |= {a for _, _, a in oldest.values() if a}
    users = {u.id: u for u in session.exec(select(AppUser).where(col(AppUser.id).in_(list(user_ids))))} if user_ids else {}
    dist_codes = {o.district_code for o in office_rows.values() if o.district_code}
    dists = {d.lgd_code: d for d in session.exec(select(GeoDistrict).where(
        col(GeoDistrict.lgd_code).in_(list(dist_codes)))).all()} if dist_codes else {}

    def person(uid: str | None) -> dict | None:
        u = users.get(uid or "")
        return {"user_id": u.id, "name": u.name} if u else None

    items = []
    for oid in ids:
        a, o, hours = agg[oid], office_rows.get(oid), sorted(h for h, _, _ in overdue.get(oid, []))
        d = dists.get(o.district_code) if o is not None and o.district_code else None
        old = oldest.get(oid)
        live = {"open": a["open"], "open_breached": len(hours),
                "oldest_overdue_hours": round(hours[-1], 1) if hours else None,
                "median_overdue_hours": round(median(hours), 1) if hours else None,
                "oldest_overdue": {"ticket_id": old[1], "overdue_hours": round(old[0], 1), "assignee": person(old[2])}
                if old else None}
        period = {"created": a["created"], "breached": a["breached"],
                  "breach_rate": round(a["breached"] / a["created"], 4) if a["created"] else None,
                  "too_few_to_rate": a["created"] < min_count}
        items.append({"office_id": oid, "office": o.name_en if o else str(oid), "level": o.level if o else None,
                      "department": o.department_code if o else None, "district": d.name_en if d else None,
                      "owner": person(o.head_user_id if o else None), "live": live, "period": period,
                      # flat copies (pre-07 shape): live open_breached / overdue, period total / breach_rate
                      "open_breached": live["open_breached"], "oldest_overdue_hours": live["oldest_overdue_hours"],
                      "median_overdue_hours": live["median_overdue_hours"], "total": period["created"],
                      "breach_rate": period["breach_rate"], "too_few_to_rate": period["too_few_to_rate"]})
    items = _rank_rows(items, "rate" if rank == "rate" else "count", rate=lambda i: i["breach_rate"],
                       count=lambda i: i["open_breached"], total=lambda i: i["live"]["median_overdue_hours"] or 0)
    start, end = _period(f, now)
    return {"rank": rank, "min_count": min_count, "live_as_of": now.isoformat(),
            "period": {"from": start.isoformat(), "to": end.isoformat()}, "items": items[:limit], "simulated": True}


def sla(session: Session, principal: Principal, f: Filters) -> dict:
    now = utcnow()
    w = where_for(principal, f, now)
    due = col(Complaint.sla_due_at)
    is_open = col(Complaint.status).in_(OPEN_STATUSES)
    buckets = {
        "breached": _count(session, [*w, is_open, due < now]),
        "due_soon": _count(session, [*w, is_open, due >= now, due < now + timedelta(hours=24)]),
        "on_track": _count(session, [*w, is_open, or_(due.is_(None), due >= now + timedelta(hours=24))]),
        "met": _count(session, [*w, ~is_open, col(Complaint.sla_breached_at).is_(None)]),
        "missed": _count(session, [*w, ~is_open, col(Complaint.sla_breached_at).is_not(None)]),
    }
    return {"buckets": buckets, "simulated": True}


def facets(session: Session, principal: Principal, f: Filters) -> dict:
    """Count per filter option, each computed with every *other* filter applied (incl. the date window and
    date_field), through the same where_for() as the list: picking an option gives exactly its count.

    Every status / priority / SLA option and every department in your scope is present (0 when empty).
    state / district / area list only places that have complaints in your scope; unmapped rows (no code)
    have no option because they can't be picked."""
    now = utcnow()
    out: dict = {}
    depts = principal.departments()
    fixed = {"department": sorted(depts) if depts is not None else list(DEPARTMENTS),
             "status": [s.value for s in Status], "priority": [p.value for p in Priority], "source": list(SOURCES)}
    active = {"department": bool(f.department), "status": bool(f.status), "priority": bool(f.priority),
              "source": bool(f.source), "language": bool(f.language), "state": bool(f.state),
              "district": bool(f.district), "area": bool(f.area), "sla": bool(f.sla and f.sla != "any")}
    full = where_for(principal, f, now)

    def where_without(name: str) -> list:
        # A facet skips only its own filter; when that filter isn't set, that is simply the full WHERE.
        return where_for(principal, f, now, skip=(name,)) if active[name] else full

    def put(name: str, pairs) -> None:
        counts = {o: 0 for o in fixed.get(name, [])}
        for k, n in pairs:
            if k is not None:
                key = str(getattr(k, "value", k))
                counts[key] = counts.get(key, 0) + n
        out[name] = counts

    # Every SLA option from one GROUP BY over a single CASE (same definitions as console.sla_clause; due_today
    # is inside due_soon because IST midnight is always less than 24 h away).
    bucket = _sla_bucket(now)
    by_bucket = dict(session.exec(select(bucket, func.count()).where(*where_without("sla")).group_by(bucket)).all())
    out["sla"] = {"breached": by_bucket.get("breached", 0),
                  "due_soon": by_bucket.get("due_today", 0) + by_bucket.get("due_soon_only", 0),
                  "due_today": by_bucket.get("due_today", 0), "on_track": by_bucket.get("on_track", 0),
                  "met": by_bucket.get("met", 0), "missed": by_bucket.get("missed", 0)}
    out["total"] = sum(by_bucket.values()) if not active["sla"] else _count(session, full)
    for name in ("department", "status", "priority", "source", "language", "state", "district", "area"):
        c = _dim_col(name)
        put(name, session.exec(select(c, func.count()).where(*where_without(name)).group_by(c)).all())
    return {k: out[k] for k in ("department", "status", "priority", "source", "language", "state", "district",
                                "area", "sla", "total")}


ANSWERED_OUTCOMES = ("answered", "pressed_1_in_progress", "in_progress", "acknowledge")


def _channel_stats(attempts: list[FollowUpAttempt], channel: str) -> dict:
    """Reminder attempts of one channel by delivery status. The buckets don't overlap:
    delivered (SMS) / answered (voice) = really sent by a provider and confirmed; sent = sent, not (yet)
    confirmed; logged_not_sent = recorded only, no SMS provider; not_sent = never left (no phone, voice platform not
    configured…); failed = the provider refused; simulated = demo-seeder rows, never counted as delivered.
    The rate is confirmed / really sent, or None when nothing was really sent."""
    confirmed_key = "delivered" if channel == "sms" else "answered"
    keys = ("sent", confirmed_key, "not_sent", "logged_not_sent", "failed", "simulated")
    counts = dict.fromkeys(keys, 0)
    for a in attempts:
        if a.status == "sent" and not a.simulated:
            ok = a.outcome == "delivered" if channel == "sms" else a.outcome in ANSWERED_OUTCOMES
            counts[confirmed_key if ok else "sent"] += 1
        elif a.simulated or a.status == "simulated":
            counts["simulated"] += 1
        else:
            key = a.status or "unknown"
            counts[key] = counts.get(key, 0) + 1
    really_sent = counts["sent"] + counts[confirmed_key]
    rate = round(counts[confirmed_key] / really_sent, 4) if really_sent else None
    if channel == "sms":
        configured = not isinstance(notifier.sms_sender, notifier.LogSmsSender)
        note = (None if configured else
                "Not sent (SMS provider not configured): reminder SMS are only recorded (logged_not_sent).")
    else:
        missing = voice_provider.missing_settings("officer_followup")
        configured = not missing
        note = (None if configured else
                f"Not placed (Voice reminder calls not configured): set {', '.join(missing)} in backend/.env.")
    return {"attempts": len(attempts), "by_status": counts, f"{confirmed_key}": counts[confirmed_key],
            f"{'delivery' if channel == 'sms' else 'answer'}_rate": rate, "provider_configured": configured,
            "status_note": note}


def followup_effectiveness(session: Session, principal: Principal, f: Filters) -> dict:
    now = utcnow()
    start, end = _period(f, now)
    ids = select(Complaint.id).where(*where_for(principal, _no_dates(f), now))
    attempts = session.exec(select(FollowUpAttempt).where(
        col(FollowUpAttempt.complaint_id).in_(ids), col(FollowUpAttempt.at) >= start,
        col(FollowUpAttempt.at) < end)).all()
    tasks = session.exec(select(FollowUpTask).where(
        col(FollowUpTask.complaint_id).in_(ids), col(FollowUpTask.opened_at) >= start,
        col(FollowUpTask.opened_at) < end)).all()
    by_channel = _tally(a.channel for a in attempts if a.channel != "console")
    by_status = _tally(a.status for a in attempts)
    sms = _channel_stats([a for a in attempts if a.channel == "sms"], "sms")
    voice = _channel_stats([a for a in attempts if a.channel == "voice"], "voice")
    with_attempt = {a.task_id for a in attempts}
    responded = [t for t in tasks if t.id in with_attempt and t.status == "satisfied"]
    first_attempt: dict = {}
    for a in attempts:
        cur = first_attempt.get(a.task_id)
        if cur is None or a.at < cur:
            first_attempt[a.task_id] = a.at
    resp_hours = sorted((as_utc(t.closed_at) - as_utc(first_attempt[t.id])) / timedelta(hours=1)
                        for t in responded if t.closed_at and t.id in first_attempt)
    reached = defaultdict(int)
    for a in attempts:
        reached[a.level] += 1
    complaints_with_tasks = len({t.complaint_id for t in tasks})
    escalation_steps = sum(1 for a in attempts if a.level in ("office_head", "state_admin", "super_admin"))
    top = len({a.task_id for a in attempts if a.level == "super_admin"})
    per_office: dict = defaultdict(lambda: {"tasks": 0, "responded": 0})
    office_of = dict(session.exec(select(Complaint.id, Complaint.office_id).where(
        col(Complaint.id).in_([t.complaint_id for t in tasks]))).all()) if tasks else {}
    for t in tasks:
        if t.id not in with_attempt:
            continue
        o = per_office[office_of.get(t.complaint_id)]
        o["tasks"] += 1
        o["responded"] += 1 if t.status == "satisfied" else 0
    office_names = {o.id: o.name_en for o in session.exec(select(Office).where(
        col(Office.id).in_([k for k in per_office if k is not None])))} if per_office else {}
    rated = [k for k, v in per_office.items() if v["tasks"] >= MIN_FOLLOWUPS]
    leaderboard = sorted(
        ({"office_id": k, "office": office_names.get(k, "No office"), "followups": per_office[k]["tasks"],
          "response_rate": round(per_office[k]["responded"] / per_office[k]["tasks"], 4)} for k in rated),
        key=lambda r: (r["response_rate"], -r["followups"]))  # worst response rate first
    return {
        "period": {"from": start.isoformat(), "to": end.isoformat()},
        "reminders_sent": len([a for a in attempts if a.channel != "console"]),
        "by_channel": by_channel,
        "by_status": by_status,
        "sms": sms,
        "voice": voice,
        "sms_delivery_rate": sms["delivery_rate"],
        "voice_answer_rate": voice["answer_rate"],
        "response_rate": round(len(responded) / len(with_attempt), 4) if with_attempt else None,
        "median_hours_to_respond": round(median(resp_hours), 1) if resp_hours else None,
        "escalations_per_100_complaints": round(escalation_steps / complaints_with_tasks * 100, 1)
        if complaints_with_tasks else None,
        "reached_super_admin": top,
        "funnel": [{"level": lvl, "attempts": reached.get(lvl, 0)}
                   for lvl in ("assignee", "office_head", "state_admin", "super_admin")],
        "office_leaderboard": leaderboard[:10],
        "office_leaderboard_min_followups": MIN_FOLLOWUPS,
        "offices_too_few_to_rate": len(per_office) - len(rated),
        "simulated_rows": sum(1 for a in attempts if a.simulated),
        "note": "Delivered / answered count only reminders a provider really sent and confirmed. Demo-seeder rows "
                "(status simulated) and SMS that were only logged (logged_not_sent) or never sent (not_sent) are "
                "counted by status, never as delivered.",
        "simulated": True,
    }
