"""The ONE scope filter (docs/plan/02 §3).

Every complaint query and aggregate in the console goes through `scope_clause(principal)` (or the helpers
below). Routers never build their own scope WHERE. Out-of-scope ids load as "not found" (404), so the
console never reveals that a complaint exists in another district.

A principal holds a list of scopes; the filter is the OR over scopes of
    department_code = :dept AND state_code = :s [AND district_code = :d [AND area_code IN (:a + child areas)]]
Super admin = no filter. Rows without a state (unmapped / general queue) are super-admin only.
"""

from dataclasses import dataclass, field

from sqlalchemy import ColumnElement, and_, false, or_
from sqlmodel import Session, col, select

from app.console_models import AppUser, GeoArea, UserScope
from app.models import Complaint

ROLES = ("super_admin", "dept_admin", "officer")


@dataclass(frozen=True)
class Scope:
    department_code: str | None
    level: str  # national|state|district|area
    state_code: int | None = None
    district_code: int | None = None
    area_codes: tuple[int, ...] = ()

    def covers(self, department: str | None, state: int | None, district: int | None, area: int | None) -> bool:
        if self.department_code is not None and department != self.department_code:
            return False
        if state is None:
            return False
        if self.level == "national":
            return True
        if state != self.state_code:
            return False
        if self.level == "state":
            return True
        if district != self.district_code:
            return False
        if self.level == "district":
            return True
        return area is not None and area in self.area_codes

    def sees_geo(self, state: int, district: int | None = None, area: int | None = None) -> bool:
        """Is this place (state, or district, or area) inside the scope? Used by the filter-bar pickers.
        A place *above* the scope's level counts when the scope lies inside it (an Indore area officer sees
        Madhya Pradesh and Indore in the pickers, but only his own areas)."""
        if self.level == "national":
            return True
        if state != self.state_code:
            return False
        if self.level == "state" or district is None:
            return True
        if district != self.district_code:
            return False
        if self.level == "district" or area is None:
            return True
        return area in self.area_codes


@dataclass
class Principal:
    user_id: str | None
    name: str
    role: str
    email: str | None = None
    office_id: int | None = None
    via: str = "session"  # session|pin
    scopes: list[Scope] = field(default_factory=list)

    @property
    def is_super_admin(self) -> bool:
        return self.role == "super_admin"

    @property
    def label(self) -> str:
        return self.name

    def covers(self, c: Complaint) -> bool:
        if self.is_super_admin:
            return True
        return any(s.covers(c.department_code, c.state_code, c.district_code, c.area_code) for s in self.scopes)

    def sees_geo(self, state: int, district: int | None = None, area: int | None = None) -> bool:
        return self.is_super_admin or any(s.sees_geo(state, district, area) for s in self.scopes)

    def departments(self) -> set[str] | None:
        """Departments this user can see. None = every department (super admin, or a cross-department scope)."""
        if self.is_super_admin or any(s.department_code is None for s in self.scopes):
            return None
        return {s.department_code for s in self.scopes if s.department_code}


PIN_PRINCIPAL_NAME = "admin (shared PIN)"


def pin_principal() -> Principal:
    """The legacy X-Admin-Pin maps to a built-in super admin (LEGACY_PIN_ENABLED)."""
    return Principal(user_id=None, name=PIN_PRINCIPAL_NAME, role="super_admin", via="pin")


def load_scopes(session: Session, user_id: str) -> list[Scope]:
    rows = session.exec(select(UserScope).where(UserScope.user_id == user_id)).all()
    scopes: list[Scope] = []
    for r in rows:
        areas: tuple[int, ...] = ()
        if r.level == "area" and r.area_code is not None:
            children = session.exec(select(GeoArea.lgd_code).where(GeoArea.parent_area_code == r.area_code)).all()
            areas = (r.area_code, *children)
        scopes.append(Scope(r.department_code, r.level, r.state_code, r.district_code, areas))
    # Area scopes for the same department + district are merged so the SQL stays small.
    return scopes


def principal_for(session: Session, user: AppUser, *, via: str = "session") -> Principal:
    return Principal(
        user_id=user.id, name=user.name, role=user.role, email=user.email, office_id=user.office_id, via=via,
        scopes=[] if user.role == "super_admin" else load_scopes(session, user.id),
    )


def _one(s: Scope) -> ColumnElement[bool]:
    parts: list[ColumnElement[bool]] = [col(Complaint.state_code).is_not(None)]
    if s.department_code is not None:
        parts.append(col(Complaint.department_code) == s.department_code)
    if s.level == "national":
        return and_(*parts)
    parts.append(col(Complaint.state_code) == s.state_code)
    if s.level == "state":
        return and_(*parts)
    parts.append(col(Complaint.district_code) == s.district_code)
    if s.level == "district":
        return and_(*parts)
    if not s.area_codes:
        return false()
    parts.append(col(Complaint.area_code).in_(s.area_codes))
    return and_(*parts)


def scope_clause(principal: Principal) -> ColumnElement[bool] | None:
    """WHERE clause limiting complaints to the principal's scope. None = no limit (super admin)."""
    if principal.is_super_admin:
        return None
    if not principal.scopes:
        return false()
    return or_(*[_one(s) for s in principal.scopes])


def scoped(stmt, principal: Principal):
    clause = scope_clause(principal)
    return stmt if clause is None else stmt.where(clause)


class ComplaintOutOfScopeError(Exception):
    """Raised as 404: the complaint doesn't exist or isn't visible to this user (never say which)."""

    def __init__(self, ref: str):
        super().__init__(
            f"No complaint {ref} in your area. Check the ticket number, or ask your department admin if it "
            "should be assigned to your office."
        )
        self.ref = ref


def load_complaint(session: Session, principal: Principal, ref: str | int) -> Complaint:
    """Load by ticket id (or numeric id) through the scope filter. Out of scope → ComplaintOutOfScopeError."""
    ref_s = str(ref).strip()
    stmt = select(Complaint)
    if ref_s.isdigit():
        stmt = stmt.where(Complaint.id == int(ref_s))
    else:
        stmt = stmt.where(Complaint.ticket_id == ref_s.upper())
    complaint = session.exec(scoped(stmt, principal)).first()
    if complaint is None:
        raise ComplaintOutOfScopeError(ref_s)
    return complaint
