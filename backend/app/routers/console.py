"""Console API v2 (session cookie or legacy PIN). Every route loads complaints through app.authz."""

import csv
import io
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlmodel import Session, col, select

from app.auth import get_principal, require_super_admin
from app.authz import Principal, load_complaint
from app.console_models import AppUser, DepartmentRow, GeoArea, GeoDistrict, GeoState, Office
from app.db import get_session
from app.domain import Priority, Status
from app.national.departments import DEPARTMENTS
from app.services import console as svc
from app.services import followups, masked_call, call_sync, stats_v2

router = APIRouter(prefix="/api/v2", tags=["console"])
legacy_router = APIRouter(prefix="/api", tags=["console"])
SessionDep = Annotated[Session, Depends(get_session)]
PrincipalDep = Annotated[Principal, Depends(get_principal)]

Text = Annotated[str, Field(min_length=3, max_length=1000)]


def _csv(value: str | None) -> list[str]:
    return [v.strip() for v in (value or "").split(",") if v.strip()]


def _ints(name: str, value: str | None) -> list[int]:
    out = []
    for v in _csv(value):
        if not v.isdigit():
            raise HTTPException(422, f"Filter '{name}' takes LGD codes (numbers), got '{v}'. Use e.g. {name}=23.")
        out.append(int(v))
    return out


def _choice(name: str, value: str | None, allowed) -> list[str]:
    vals = _csv(value)
    bad = [v for v in vals if v not in allowed]
    if bad:
        raise HTTPException(422, f"Unknown {name} '{bad[0]}'. Use one of: {', '.join(allowed)}.")
    return vals


def filters_dep(
    state: str | None = None, district: str | None = None, area: str | None = None,
    department: str | None = None, dept: Annotated[str | None, Query(description="alias of department")] = None,
    subcategory: str | None = None, status_: Annotated[str | None, Query(alias="status")] = None,
    priority: str | None = None, sla: str | None = None,
    from_: Annotated[date | None, Query(alias="from", description="IST date, inclusive")] = None,
    to: Annotated[date | None, Query(description="IST date, inclusive")] = None,
    date_field: Literal["created", "resolved"] = "created",
    language: str | None = None, source: str | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    assigned: Annotated[str | None, Query(description="'me' = assigned to me")] = None,
    assigned_to_me: bool = False, unassigned: bool = False, office_id: int | None = None,
    routing_level: str | None = None,
    callback: Annotated[str | None, Query(description="due|delivered|failed: citizen-update call state")] = None,
) -> svc.Filters:
    if sla and sla not in svc.SLA_STATES:
        raise HTTPException(422, f"Unknown sla '{sla}'. Use one of: {', '.join(svc.SLA_STATES)}.")
    if callback and callback not in svc.CALLBACK_STATES:
        raise HTTPException(422, f"Unknown callback '{callback}'. Use one of: {', '.join(svc.CALLBACK_STATES)}.")
    if from_ and to and from_ > to:
        raise HTTPException(422, f"'from' ({from_}) is after 'to' ({to}). Swap the dates.")
    return svc.Filters(
        state=_ints("state", state), district=_ints("district", district), area=_ints("area", area),
        department=_choice("department", ",".join(filter(None, [department, dept])) or None, list(DEPARTMENTS)),
        subcategory=_csv(subcategory), status=_choice("status", status_, [s.value for s in Status]),
        priority=_choice("priority", priority, [p.value for p in Priority]), sla=sla, date_from=from_, date_to=to,
        date_field=date_field, language=_csv(language), source=_choice("source", source, svc.SOURCES), q=q,
        assigned_to_me=assigned_to_me or assigned == "me", unassigned=unassigned, office_id=office_id,
        routing_level=_csv(routing_level), callback=callback,
    )


FiltersDep = Annotated[svc.Filters, Depends(filters_dep)]


# ------------------------------------------------------------------------------------------ reference data
@router.get("/departments")
def departments(session: SessionDep, _: PrincipalDep):
    rows = {d.code: d for d in session.exec(select(DepartmentRow)).all()}
    return {"items": [{"code": d.code, "code3": d.code3, "name_en": d.name_en, "name_hi": d.name_hi,
                       "helpline": d.helpline, "default_sla_hours": d.default_sla_hours, "seeded": d.code in rows,
                       "subcategories": [{"code": s.code, "label_en": s.en, "label_hi": s.hi, "sla_hours": s.sla_hours}
                                         for s in d.subcategories]} for d in DEPARTMENTS.values()]}


@router.get("/geo/states")
def geo_states(session: SessionDep, principal: PrincipalDep):
    """States for the filter bar. Scoped users get only the states their scopes lie in."""
    rows = session.exec(select(GeoState).order_by(GeoState.name_en)).all()
    return {"items": [{"code": s.lgd_code, "iso": s.iso_code, "name_en": s.name_en, "name_hi": s.name_hi}
                      for s in rows if principal.sees_geo(s.lgd_code)],
            "scope_limited": not principal.is_super_admin}


@router.get("/geo/districts")
def geo_districts(session: SessionDep, principal: PrincipalDep, state: int | None = None):
    """Districts for the filter bar (optionally of one state). Scoped users get only in-scope districts."""
    q = select(GeoDistrict).order_by(GeoDistrict.name_en)
    if state is not None:
        q = q.where(GeoDistrict.state_code == state)
    return {"items": [{"code": d.lgd_code, "state_code": d.state_code, "name_en": d.name_en, "name_hi": d.name_hi}
                      for d in session.exec(q).all() if principal.sees_geo(d.state_code, d.lgd_code)],
            "scope_limited": not principal.is_super_admin}


@router.get("/geo/areas")
def geo_areas(session: SessionDep, principal: PrincipalDep, district: int | None = None):
    """Areas for the filter bar (optionally of one district). An area-scoped officer gets only his own areas
    (and their child wards)."""
    q = select(GeoArea).order_by(GeoArea.name_en)
    if district is not None:
        q = q.where(GeoArea.district_code == district)
    return {"items": [{"code": a.lgd_code, "district_code": a.district_code, "state_code": a.state_code,
                       "kind": a.kind, "name_en": a.name_en, "name_hi": a.name_hi, "pincodes": a.pincodes or []}
                      for a in session.exec(q).all() if principal.sees_geo(a.state_code, a.district_code, a.lgd_code)],
            "scope_limited": not principal.is_super_admin}


@router.get("/offices")
def offices(session: SessionDep, principal: PrincipalDep, department: str | None = None, state: int | None = None,
            district: int | None = None):
    q = select(Office).where(col(Office.active).is_(True))
    if department:
        q = q.where(Office.department_code == department)
    if state is not None:
        q = q.where(Office.state_code == state)
    if district is not None:
        q = q.where(Office.district_code == district)
    items = []
    for o in session.exec(q).all():
        if not principal.is_super_admin and not any(
                s.covers(o.department_code, o.state_code, o.district_code, o.area_code) or
                (s.department_code == o.department_code and (s.level == "national" or s.state_code == o.state_code))
                for s in principal.scopes):
            continue
        head = session.get(AppUser, o.head_user_id) if o.head_user_id else None
        items.append({"id": o.id, "department_code": o.department_code, "level": o.level, "state_code": o.state_code,
                      "district_code": o.district_code, "area_code": o.area_code, "name_en": o.name_en,
                      "name_hi": o.name_hi, "phone": o.phone, "head": {"user_id": head.id, "name": head.name} if head else None})
    return {"items": items}


# ------------------------------------------------------------------------------------------ complaints
@router.get("/complaints")
def list_complaints(session: SessionDep, principal: PrincipalDep, f: FiltersDep,
                    sort: Annotated[str, Query(description=", ".join(svc.SORTS))] = "-created_at",
                    limit: Annotated[int, Query(ge=1, le=200)] = 50, offset: Annotated[int, Query(ge=0)] = 0):
    if sort not in svc.SORTS:
        raise HTTPException(422, f"Unknown sort '{sort}'. Use one of: {', '.join(svc.SORTS)}.")
    return svc.list_complaints(session, principal, f, sort=sort, limit=limit, offset=offset)


@router.get("/complaints/export.csv")
def export_csv(session: SessionDep, principal: PrincipalDep, f: FiltersDep):
    """CSV of the filtered queue (max 5000 rows). Never contains a phone number."""
    rows = svc.export_rows(session, principal, f)
    buf = io.StringIO()
    cols = list(rows[0].keys()) if rows else ["ticket_id"]
    writer = csv.DictWriter(buf, fieldnames=cols)
    writer.writeheader()
    writer.writerows(rows)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": 'attachment; filename="shikayat-complaints-simulated.csv"'})


@router.get("/complaints/{ticket_id}")
def get_detail(ticket_id: str, session: SessionDep, principal: PrincipalDep):
    return svc.detail(session, principal, load_complaint(session, principal, ticket_id))


class StatusIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Status
    note: Text = Field(description="Reason for the change (required)")
    citizen_visible: bool | None = Field(default=None, description="Default: true for resolved/rejected")


@router.post("/complaints/{ticket_id}/status")
def change_status(ticket_id: str, body: StatusIn, session: SessionDep, principal: PrincipalDep):
    c = load_complaint(session, principal, ticket_id)
    svc.change_status(session, principal, c, body.status, body.note, body.citizen_visible)
    return svc.detail(session, principal, c)


class ReasonIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note: Text | None = None


@router.post("/complaints/{ticket_id}/acknowledge")
def acknowledge(ticket_id: str, session: SessionDep, principal: PrincipalDep, body: ReasonIn | None = None):
    c = load_complaint(session, principal, ticket_id)
    svc.change_status(session, principal, c, Status.ACKNOWLEDGED, (body.note if body and body.note else "Acknowledged"),
                      False)
    return svc.detail(session, principal, c)


class ResolveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    resolution_note: Text


@router.post("/complaints/{ticket_id}/resolve")
def resolve(ticket_id: str, body: ResolveIn, session: SessionDep, principal: PrincipalDep):
    c = load_complaint(session, principal, ticket_id)
    svc.change_status(session, principal, c, Status.RESOLVED, body.resolution_note, True)
    return svc.detail(session, principal, c)


class EscalateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: Text


@router.post("/complaints/{ticket_id}/escalate")
def escalate(ticket_id: str, body: EscalateIn, session: SessionDep, principal: PrincipalDep):
    c = load_complaint(session, principal, ticket_id)
    svc.change_status(session, principal, c, Status.ESCALATED, body.reason, False)
    return svc.detail(session, principal, c)


class PriorityIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    priority: Priority
    reason: Text


@router.post("/complaints/{ticket_id}/priority")
def priority(ticket_id: str, body: PriorityIn, session: SessionDep, principal: PrincipalDep):
    c = load_complaint(session, principal, ticket_id)
    svc.change_priority(session, principal, c, body.priority, body.reason)
    return svc.detail(session, principal, c)


class NoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: Annotated[str, Field(min_length=2, max_length=2000)]
    visibility: Literal["internal", "citizen"] = "internal"


@router.post("/complaints/{ticket_id}/notes", status_code=status.HTTP_201_CREATED)
def add_note(ticket_id: str, body: NoteIn, session: SessionDep, principal: PrincipalDep):
    c = load_complaint(session, principal, ticket_id)
    n = svc.add_note(session, principal, c, body.text, body.visibility)
    return {"id": n.id, "visibility": n.visibility, "text": n.text, "author": n.author_name,
            "created_at": svc._iso(n.created_at)}


class AssignIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: str
    role: Literal["lead", "support"] = "lead"
    reason: Text


@router.post("/complaints/{ticket_id}/assignees")
def assign(ticket_id: str, body: AssignIn, session: SessionDep, principal: PrincipalDep):
    c = load_complaint(session, principal, ticket_id)
    svc.assign(session, principal, c, body.user_id, body.role, body.reason)
    return svc.detail(session, principal, c)


@router.delete("/complaints/{ticket_id}/assignees/{user_id}")
def unassign(ticket_id: str, user_id: str, session: SessionDep, principal: PrincipalDep,
             reason: Annotated[str, Query(min_length=3, max_length=300)] = "Removed by supervisor"):
    c = load_complaint(session, principal, ticket_id)
    svc.unassign(session, principal, c, user_id, reason)
    return svc.detail(session, principal, c)


@router.get("/complaints/{ticket_id}/assignable-officers")
def assignable(ticket_id: str, session: SessionDep, principal: PrincipalDep):
    c = load_complaint(session, principal, ticket_id)
    return {"items": svc.assignable_officers(session, principal, c),
            "can_reassign": svc.can_manage_assignments(session, principal, c)}


# ------------------------------------------------------------------------------------------ stats
@router.get("/stats/summary")
def stats_summary(session: SessionDep, principal: PrincipalDep, f: FiltersDep):
    return stats_v2.summary(session, principal, f)


MinCount = Annotated[int, Query(ge=1, le=100000, description="rows with fewer complaints in the period are "
                                                               "too_few_to_rate and never ranked by rate")]


@router.get("/stats/by")
def stats_by(session: SessionDep, principal: PrincipalDep, f: FiltersDep,
             dim: Annotated[str, Query(description=", ".join(stats_v2.DIMS))] = "state",
             rank: Literal["total", "count", "rate"] = "total", min_count: MinCount = stats_v2.MIN_COUNT,
             live: Annotated[bool, Query(description="add open_now / breached_open_now (no date window)")] = False):
    if dim not in stats_v2.DIMS:
        raise HTTPException(422, f"Unknown dim '{dim}'. Use one of: {', '.join(stats_v2.DIMS)}.")
    return stats_v2.by(session, principal, f, dim, rank=rank, min_count=min_count, live=live)


@router.get("/stats/matrix")
def stats_matrix(session: SessionDep, principal: PrincipalDep, f: FiltersDep,
                 rows: Literal["state", "district"] = "state", rank: Literal["count", "rate", "total"] = "count",
                 min_count: MinCount = stats_v2.MIN_COUNT,
                 live: Annotated[bool, Query(description="add open_now / breached_open_now (no date window)")] = False):
    return stats_v2.matrix(session, principal, f, rows, rank=rank, min_count=min_count, live=live)


@router.get("/stats/trend")
def stats_trend(session: SessionDep, principal: PrincipalDep, f: FiltersDep,
                days: Annotated[int, Query(ge=1, le=180)] = 30, dim: Literal["department"] | None = None):
    return stats_v2.trend(session, principal, f, days=days, dim=dim)


@router.get("/stats/top-subcategories")
def stats_top(session: SessionDep, principal: PrincipalDep, f: FiltersDep,
              limit: Annotated[int, Query(ge=1, le=50)] = 10):
    return stats_v2.top_subcategories(session, principal, f, limit)


@router.get("/stats/offices")
def stats_offices(session: SessionDep, principal: PrincipalDep, f: FiltersDep,
                  rank: Literal["count", "rate"] = "count", limit: Annotated[int, Query(ge=1, le=100)] = 10,
                  min_count: MinCount = stats_v2.MIN_COUNT):
    return stats_v2.offices(session, principal, f, rank=rank, limit=limit, min_count=min_count)


@router.get("/stats/sla")
def stats_sla(session: SessionDep, principal: PrincipalDep, f: FiltersDep):
    return stats_v2.sla(session, principal, f)


@router.get("/stats/facets")
def stats_facets(session: SessionDep, principal: PrincipalDep, f: FiltersDep):
    return stats_v2.facets(session, principal, f)


@router.get("/stats/followups")
def stats_followups(session: SessionDep, principal: PrincipalDep, f: FiltersDep):
    return stats_v2.followup_effectiveness(session, principal, f)


# ------------------------------------------------------------------------------------------ masked call + admin
class CallIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: Annotated[str, Field(max_length=300)] | None = None


@legacy_router.post("/complaints/{complaint_ref}/call-citizen", status_code=status.HTTP_202_ACCEPTED)
def call_citizen(complaint_ref: str, session: SessionDep, principal: PrincipalDep, body: CallIn | None = None):
    """Masked call (doc 02 §5.3): rings the officer first, then the Officer Connect agent transfers to the citizen."""
    c = load_complaint(session, principal, complaint_ref)
    if principal.user_id is None:
        raise HTTPException(403, "Sign in with your own officer account to call citizens (the shared PIN can't).")
    if not masked_call.is_assignee_or_head(session, principal.user_id, c):
        raise HTTPException(403, f"Only officers assigned to {c.ticket_id} (or the office head) can call the citizen.")
    officer = session.get(AppUser, principal.user_id)
    bridge = masked_call.start_bridge(session, officer, c, reason=body.reason if body else None)  # type: ignore[arg-type]
    out = {"call_bridge_id": bridge.id, "status": bridge.status, "ticket_id": c.ticket_id}
    if bridge.status == "dialing_officer":
        return {**out, "message": "We are calling your phone first. When you pick up, we will connect the citizen. "
                                  "Both sides will see the Shikayat Saathi number."}
    code = 503 if bridge.status == "not_sent" else 502
    return JSONResponse(status_code=code, content={
        **out, "detail": f"Couldn't place the call for {c.ticket_id}: {bridge.failure_reason}"})


admin_router = APIRouter(prefix="/api/admin/followups", tags=["admin"])


@admin_router.post("/run")
def run_followups(session: SessionDep, _: Annotated[Principal, Depends(require_super_admin)]):
    """Run one follow-up engine pass now (super admin)."""
    return {"ran": True, **followups.run(session).to_dict()}


voice_admin_router = APIRouter(prefix="/api/admin/calls", tags=["admin"])


@voice_admin_router.post("/sync")
def run_call_sync(session: SessionDep, _: Annotated[Principal, Depends(require_super_admin)],
                   lookback_days: Annotated[int | None, Query(ge=1, le=30)] = None):
    """Pull finished calls (transcript, recording, analysis) from the voice platform now (super admin)."""
    try:
        return {"ran": True, **call_sync.sync(session, lookback_days=lookback_days).as_dict()}
    except call_sync.CallSyncNotConfigured as exc:
        return JSONResponse(status_code=503, content={"detail": str(exc)})
