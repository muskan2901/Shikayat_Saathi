"""Seed geography, departments, offices and staff (idempotent: by primary key / seed_key).

Offices: one per department × district for municipal, electricity, water and cyber_fraud, a state-level fallback
for each of those, and national offices for cyber_fraud (I4C 1930), banking (RBI CMS) and consumer (NCH 1915).
Not every district gets a water office, so the state fallback is exercised. `general` has no office: it always
goes to the super-admin general queue (doc 02 §2).

Staff: every district office gets a placeholder head (no password, can't sign in) so auto-assignment works
everywhere. Named demo accounts (app/demo_accounts.py) get generated passwords.
"""

from sqlmodel import Session, select

from app.console_models import AppUser, DepartmentRow, GeoArea, GeoDistrict, GeoState, Office, UserScope
from app.national.departments import DEPARTMENTS
from app.national.geo_data import DISCOM, DISTRICTS, STATES

DISTRICT_DEPTS = ("municipal", "electricity", "water", "cyber_fraud")
# Water offices only in these districts; elsewhere water routes to the state office (fallback demo).
WATER_DISTRICTS = {435, 416, 519, 521, 162, 572, 110, 230, 603, 536, 77, 438, 341}


def _office_name(dept: str, level: str, state: GeoState, district: GeoDistrict | None) -> tuple[str, str]:
    place_en = district.name_en if district else state.name_en
    place_hi = district.name_hi if district else state.name_hi
    if dept == "municipal":
        return (f"{place_en} Municipal Corporation" if district else f"{state.name_en} Urban Development Dept.",
                f"{place_hi} नगर निगम" if district else f"{state.name_hi} नगरीय विकास विभाग")
    if dept == "electricity":
        discom = DISCOM.get(state.lgd_code, "State DISCOM")
        return (f"{discom}, {place_en} Circle" if district else discom,
                f"बिजली विभाग, {place_hi} सर्किल" if district else f"{state.name_hi} बिजली वितरण कंपनी")
    if dept == "water":
        return (f"{place_en} Water Works" if district else f"{state.name_en} PHED (state water cell)",
                f"{place_hi} जलकार्य विभाग" if district else f"{state.name_hi} लोक स्वास्थ्य यांत्रिकी विभाग")
    if dept == "cyber_fraud":
        return (f"{place_en} District Cyber Cell" if district else f"{state.name_en} State Cyber HQ",
                f"{place_hi} ज़िला साइबर सेल" if district else f"{state.name_hi} राज्य साइबर मुख्यालय")
    d = DEPARTMENTS[dept]
    return f"{d.name_en}, {place_en}", f"{d.name_hi}, {place_hi}"


def seed_geography(session: Session) -> int:
    n = 0
    for code, iso, en, hi, aliases in STATES:
        if session.get(GeoState, code) is None:
            session.add(GeoState(lgd_code=code, iso_code=iso, name_en=en, name_hi=hi, aliases=aliases))
            n += 1
    session.flush()
    for code, state, en, hi, aliases, areas in DISTRICTS:
        if session.get(GeoDistrict, code) is None:
            session.add(GeoDistrict(lgd_code=code, state_code=state, name_en=en, name_hi=hi, aliases=aliases))
            n += 1
        session.flush()
        for acode, kind, aen, ahi, aaliases, pins in areas:
            if session.get(GeoArea, acode) is None:
                session.add(GeoArea(lgd_code=acode, district_code=code, state_code=state, kind=kind, name_en=aen,
                                    name_hi=ahi, aliases=aaliases, pincodes=pins, source="local"))
                n += 1
    session.flush()
    return n


def seed_departments(session: Session) -> int:
    n = 0
    for d in DEPARTMENTS.values():
        if session.get(DepartmentRow, d.code) is None:
            session.add(DepartmentRow(
                code=d.code, name_en=d.name_en, name_hi=d.name_hi, helpline=d.helpline,
                default_sla_hours=d.default_sla_hours,
                subcategories={s.code: {"en": s.en, "hi": s.hi, "sla_hours": s.sla_hours} for s in d.subcategories},
            ))
            n += 1
    session.flush()
    return n


def _office(session: Session, key: str, **kw) -> Office:
    o = session.exec(select(Office).where(Office.seed_key == key)).first()
    if o is None:
        o = Office(seed_key=key, **kw)
        session.add(o)
        session.flush()
    return o


def _placeholder_head(session: Session, office: Office, state: GeoState, district: GeoDistrict) -> AppUser:
    key = f"head:{office.seed_key}"
    u = session.exec(select(AppUser).where(AppUser.seed_key == key)).first()
    if u is None:
        u = AppUser(email=f"head.{office.department_code}.{district.lgd_code}@staff.shikayat.demo",
                    name=f"Head, {district.name_en} {DEPARTMENTS[office.department_code].name_en}",
                    designation="Office head (placeholder, no login)", role="officer", office_id=office.id,
                    seed_key=key)
        session.add(u)
        session.flush()
        session.add(UserScope(user_id=u.id, department_code=office.department_code, level="district",
                              state_code=state.lgd_code, district_code=district.lgd_code))
    if office.head_user_id is None:
        office.head_user_id = u.id
        session.add(office)
    return u


def seed_offices(session: Session) -> int:
    before = len(session.exec(select(Office.id)).all())
    states = {s.lgd_code: s for s in session.exec(select(GeoState)).all()}
    for dept in DISTRICT_DEPTS:
        d = DEPARTMENTS[dept]
        for code, state in states.items():
            en, hi = _office_name(dept, "state", state, None)
            _office(session, f"office:{dept}:state:{code}", department_code=dept, level="state", state_code=code,
                    name_en=en, name_hi=hi, phone=d.helpline, next_steps_en=d.next_steps_en,
                    next_steps_hi=d.next_steps_hi, office_hours="10:00–17:30 IST, Mon–Sat")
    for code, state_code, *_ in DISTRICTS:
        district = session.get(GeoDistrict, code)
        state = states[state_code]
        for dept in DISTRICT_DEPTS:
            if dept == "water" and code not in WATER_DISTRICTS:
                continue
            d = DEPARTMENTS[dept]
            en, hi = _office_name(dept, "district", state, district)
            o = _office(session, f"office:{dept}:district:{code}", department_code=dept, level="district",
                        state_code=state_code, district_code=code, name_en=en, name_hi=hi, phone=d.helpline,
                        next_steps_en=d.next_steps_en, next_steps_hi=d.next_steps_hi,
                        office_hours="10:00–17:30 IST, Mon–Sat")
            _placeholder_head(session, o, state, district)  # type: ignore[arg-type]
    for dept in ("cyber_fraud", "banking", "consumer"):
        d = DEPARTMENTS[dept]
        assert d.national_office is not None
        _office(session, f"office:{dept}:national", department_code=dept, level="national",
                name_en=d.national_office[0], name_hi=d.national_office[1], phone=d.helpline,
                next_steps_en=d.next_steps_en, next_steps_hi=d.next_steps_hi, office_hours="24x7 helpline")
    session.flush()
    return len(session.exec(select(Office.id)).all()) - before


def office_by_key(session: Session, key: str) -> Office | None:
    return session.exec(select(Office).where(Office.seed_key == key)).first()


def seed_reference(session: Session) -> dict[str, int]:
    """Geography + departments + offices + placeholder heads. Commits."""
    out = {"geography": seed_geography(session), "departments": seed_departments(session),
           "offices": seed_offices(session)}
    session.commit()
    return out
