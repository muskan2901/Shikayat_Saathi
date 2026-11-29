"""Console sign-in: POST /api/auth/login, POST /api/auth/logout, GET /api/auth/me, PUT /api/auth/me/phone."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlmodel import Session

from app import auth, demo_accounts
from app.authz import Principal, principal_for
from app.config import Settings, get_settings
from app.console_models import AppUser, GeoArea, GeoDistrict, GeoState, Office
from app.db import get_session
from app.phone import PhoneFormatError, mask, protect

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth", tags=["auth"])
SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
PrincipalDep = Annotated[Principal, Depends(auth.get_principal)]


class LoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=1, max_length=200, description="Email, or the demo handle before @shikayat.demo")
    password: str = Field(min_length=1, max_length=200)


class PhoneIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    phone: str = Field(min_length=10, max_length=20)


def me_payload(session: Session, principal: Principal) -> dict:
    scopes = []
    for s in principal.scopes:
        st = session.get(GeoState, s.state_code) if s.state_code else None
        d = session.get(GeoDistrict, s.district_code) if s.district_code else None
        areas = [a for a in (session.get(GeoArea, code) for code in s.area_codes) if a]
        scopes.append({"department_code": s.department_code, "level": s.level, "state_code": s.state_code,
                       "state_name": st.name_en if st else None, "district_code": s.district_code,
                       "district_name": d.name_en if d else None,
                       "area_codes": list(s.area_codes), "area_names": [a.name_en for a in areas]})
    user = session.get(AppUser, principal.user_id) if principal.user_id else None
    office = session.get(Office, principal.office_id) if principal.office_id else None
    # Filter levels the UI should lock (🔒) because every scope fixes them.
    locked = {}
    if scopes and not principal.is_super_admin:
        for key in ("department_code", "state_code", "district_code"):
            vals = {s[key] for s in scopes}
            if len(vals) == 1 and None not in vals:
                locked[key.replace("_code", "")] = vals.pop()
    return {
        "user_id": principal.user_id, "name": principal.name, "email": principal.email, "role": principal.role,
        "via": principal.via, "designation": user.designation if user else None,
        "office": {"id": office.id, "name_en": office.name_en, "department_code": office.department_code} if office else None,
        "is_office_head": bool(office and office.head_user_id == principal.user_id),
        "phone_masked": mask(user.phone_last4) if user else None, "scopes": scopes, "locked_filters": locked,
        "simulated": True,
    }


@router.get("/config")
def auth_config(settings: SettingsDep):
    """How the login page should offer sign-in. Public, and never touches the PIN lockout."""
    out: dict = {"pin_login_enabled": settings.legacy_pin_enabled, "otp_enabled": False}
    if settings.show_demo_logins:
        try:
            out["demo_logins"] = demo_accounts.public_demo_logins(settings)
        except ValueError:
            # The demo accounts file is corrupt: the page just shows no demo logins; the details are in the log.
            logger.exception("Couldn't read the demo accounts file %s for the sign-in page", settings.demo_accounts_file)
            out["demo_logins"] = []
    return out


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, session: SessionDep, settings: SettingsDep):
    try:
        result = auth.login(session, settings, email=body.email, password=body.password,
                            ip=auth.request_ip(request, settings), user_agent=request.headers.get("user-agent"))
    except auth.LoginError as exc:
        headers = {"Retry-After": str(exc.retry_after)} if exc.retry_after else None
        raise HTTPException(exc.status_code, exc.message, headers=headers) from exc
    response.set_cookie(settings.session_cookie_name, result.token, httponly=True, samesite="strict",
                        secure=settings.session_cookie_secure, max_age=settings.session_absolute_days * 86400,
                        path="/")
    return me_payload(session, principal_for(session, result.user))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, session: SessionDep, settings: SettingsDep):
    token = request.cookies.get(settings.session_cookie_name)
    if token:
        auth.logout(session, token)
    response.delete_cookie(settings.session_cookie_name, path="/")
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me")
def me(principal: PrincipalDep, session: SessionDep):
    return me_payload(session, principal)


@router.put("/me/phone")
def set_my_phone(body: PhoneIn, principal: PrincipalDep, session: SessionDep):
    """Your own mobile: we ring it first for masked calls and send reminders to it. Stored encrypted."""
    if principal.user_id is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "The shared PIN has no profile. Sign in with your own account.")
    user = session.get(AppUser, principal.user_id)
    try:
        p = protect(body.phone)
    except PhoneFormatError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Phone {exc}.") from exc
    user.phone_enc, user.phone_hash, user.phone_last4 = p.enc, p.hash, p.last4  # type: ignore[union-attr]
    session.add(user)
    session.commit()
    return {"phone_masked": mask(p.last4)}
