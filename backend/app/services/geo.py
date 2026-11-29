"""Geography lookups and spoken-location resolution (resolve_location, doc 02 §4.2).

The demo has ~100 geography rows, so matching is done in Python over all rows per call: normalise the text,
then whole-word alias matching (Latin and Devanagari names + aliases) and pincodes. At national scale this
becomes the trigram/alias index described in doc 02.
"""

import re
from dataclasses import dataclass

from sqlmodel import Session, select

from app.console_models import GeoArea, GeoDistrict, GeoState

_PUNCT = re.compile(r"[,.;:!?।|()\[\]{}\"'`/\\\-_]+")
_SPACES = re.compile(r"\s+")
_PIN = re.compile(r"(?<!\d)([1-9]\d{5})(?!\d)")


def normalize(text: str) -> str:
    return _SPACES.sub(" ", _PUNCT.sub(" ", (text or "").lower())).strip()


def _names(*values: str | None, aliases: list[str] | None = None) -> set[str]:
    out = {normalize(v) for v in values if v}
    out.update(normalize(a) for a in (aliases or []) if a)
    return {n for n in out if n}


def _hit(names: set[str], padded: str) -> int:
    """Length of the longest alias found as whole words (0 = no match)."""
    best = 0
    for n in names:
        if f" {n} " in padded:
            best = max(best, len(n))
    return best


@dataclass
class Candidate:
    state: GeoState
    district: GeoDistrict | None
    area: GeoArea | None
    confidence: float

    def to_dict(self) -> dict:
        parts_en = [p.name_en for p in (self.area, self.district, self.state) if p is not None]
        parts_hi = [p.name_hi for p in (self.area, self.district, self.state) if p is not None]
        return {
            "state": {"code": self.state.lgd_code, "name_en": self.state.name_en, "name_hi": self.state.name_hi},
            "district": ({"code": self.district.lgd_code, "name_en": self.district.name_en,
                          "name_hi": self.district.name_hi} if self.district else None),
            "area": ({"code": self.area.lgd_code, "kind": self.area.kind, "name_en": self.area.name_en,
                      "name_hi": self.area.name_hi} if self.area else None),
            # Flat copies for agent-tool response_jq convenience.
            "state_code": self.state.lgd_code,
            "district_code": self.district.lgd_code if self.district else None,
            "area_code": self.area.lgd_code if self.area else None,
            "label_en": ", ".join(parts_en),
            "label_hi": ", ".join(parts_hi),
            "confidence": round(self.confidence, 2),
        }


@dataclass
class GeoIndex:
    states: dict[int, GeoState]
    districts: dict[int, GeoDistrict]
    areas: dict[int, GeoArea]


def load_index(session: Session) -> GeoIndex:
    return GeoIndex(
        states={s.lgd_code: s for s in session.exec(select(GeoState)).all()},
        districts={d.lgd_code: d for d in session.exec(select(GeoDistrict)).all()},
        areas={a.lgd_code: a for a in session.exec(select(GeoArea)).all()},
    )


def resolve(session: Session, text: str, *, pincode: str | None = None, index: GeoIndex | None = None) -> list[Candidate]:
    idx = index or load_index(session)
    padded = f" {normalize(text)} "
    pins = set(_PIN.findall(text or ""))
    if pincode:
        pins.add(pincode.strip())

    state_hits = {c: _hit(_names(s.name_en, s.name_hi, aliases=s.aliases), padded) for c, s in idx.states.items()}
    district_hits = {c: _hit(_names(d.name_en, d.name_hi, aliases=d.aliases), padded) for c, d in idx.districts.items()}
    cands: dict[tuple, Candidate] = {}

    def add(c: Candidate) -> None:
        key = (c.state.lgd_code, c.district.lgd_code if c.district else None, c.area.lgd_code if c.area else None)
        if key not in cands or cands[key].confidence < c.confidence:
            cands[key] = c

    matched_area_districts: set[int] = set()
    for a in idx.areas.values():
        hit = _hit(_names(a.name_en, a.name_hi, aliases=a.aliases), padded)
        pin_hit = bool(pins & set(a.pincodes or []))
        if not hit and not pin_hit:
            continue
        district = idx.districts.get(a.district_code)
        state = idx.states.get(a.state_code)
        if district is None or state is None:
            continue
        conf = 0.55
        if district_hits.get(district.lgd_code):
            conf += 0.3
        if state_hits.get(state.lgd_code):
            conf += 0.08
        if pin_hit:
            conf = max(conf, 0.9) + (0.05 if hit else 0)
        matched_area_districts.add(district.lgd_code)
        add(Candidate(state, district, a, min(conf, 0.97)))

    for code, hit in district_hits.items():
        if not hit or code in matched_area_districts:
            continue
        d = idx.districts[code]
        state = idx.states.get(d.state_code)
        if state is None:
            continue
        add(Candidate(state, d, None, 0.6 + (0.1 if state_hits.get(state.lgd_code) else 0)))

    if not cands:
        for code, hit in state_hits.items():
            if hit:
                add(Candidate(idx.states[code], None, None, 0.3))

    ordered = sorted(cands.values(), key=lambda c: (-c.confidence, c.state.lgd_code))
    # An area matched together with its district beats bare-district matches elsewhere.
    return ordered[:5]


def needs_clarification(cands: list[Candidate]) -> bool:
    if not cands:
        return True
    top = cands[0]
    if top.district is None:
        return True
    return len(cands) > 1 and cands[1].confidence >= top.confidence - 0.1


def best_codes(session: Session, text: str | None) -> tuple[int | None, int | None, int | None]:
    """(state, district, area) for free text when the match is unambiguous, else Nones (best effort)."""
    if not text:
        return None, None, None
    cands = resolve(session, text)
    if not cands or needs_clarification(cands):
        return None, None, None
    top = cands[0]
    return top.state.lgd_code, top.district.lgd_code if top.district else None, top.area.lgd_code if top.area else None


class GeoCodeError(ValueError):
    def __init__(self, field: str, message: str, message_hi: str):
        super().__init__(message)
        self.field, self.message, self.message_hi = field, message, message_hi


def complete_codes(session: Session, state: int | None, district: int | None, area: int | None) -> tuple[int | None, int | None, int | None]:
    """Fill parents from children and check consistency. Unknown codes raise GeoCodeError naming the field."""
    if area is not None:
        a = session.get(GeoArea, area)
        if a is None:
            raise GeoCodeError("area_code", f"Area code {area} is not in our location list.",
                               "यह मोहल्ला हमारी सूची में नहीं मिला।")
        if district is not None and district != a.district_code:
            raise GeoCodeError("area_code", f"Area {area} ({a.name_en}) is not in district {district}.",
                               "मोहल्ला और ज़िला मेल नहीं खाते।")
        district = a.district_code
    if district is not None:
        d = session.get(GeoDistrict, district)
        if d is None:
            raise GeoCodeError("district_code", f"District code {district} is not in our location list.",
                               "यह ज़िला हमारी सूची में नहीं मिला।")
        if state is not None and state != d.state_code:
            raise GeoCodeError("district_code", f"District {district} ({d.name_en}) is not in state {state}.",
                               "ज़िला और राज्य मेल नहीं खाते।")
        state = d.state_code
    if state is not None and session.get(GeoState, state) is None:
        raise GeoCodeError("state_code", f"State code {state} is not in our location list.",
                           "यह राज्य हमारी सूची में नहीं मिला।")
    return state, district, area


def names_for(session: Session, state: int | None, district: int | None, area: int | None) -> dict:
    s = session.get(GeoState, state) if state is not None else None
    d = session.get(GeoDistrict, district) if district is not None else None
    a = session.get(GeoArea, area) if area is not None else None
    return {
        "state": {"code": s.lgd_code, "name_en": s.name_en, "name_hi": s.name_hi, "iso": s.iso_code} if s else None,
        "district": {"code": d.lgd_code, "name_en": d.name_en, "name_hi": d.name_hi} if d else None,
        "area": {"code": a.lgd_code, "name_en": a.name_en, "name_hi": a.name_hi, "kind": a.kind} if a else None,
    }
