"""Console sign-in: argon2id passwords, server-side sessions in an HttpOnly cookie, per-account and per-IP lockout.

The legacy shared X-Admin-Pin keeps working while LEGACY_PIN_ENABLED is true (default); it maps to a built-in
super admin (app.authz.pin_principal).
"""

import hashlib
import logging
import secrets
from dataclasses import dataclass
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import delete
from sqlmodel import Session, col, func, select

from app.authz import Principal, pin_principal, principal_for
from app.config import Settings, get_settings
from app.console_models import AppUser, AuthSession
from app.db import get_session
from app.deps import check_admin_pin, client_ip
from app.domain import as_utc, utcnow
from app.models import AdminAuthFailure

log = logging.getLogger(__name__)

_hasher = PasswordHasher()
DEMO_EMAIL_DOMAIN = "shikayat.demo"
IP_WINDOW = timedelta(minutes=15)
IP_MAX_FAILURES = 30
MIN_PASSWORD_LENGTH = 10


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(stored_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(stored_hash, password)
    except VerifyMismatchError:
        return False
    except (InvalidHashError, VerificationError):
        log.warning("Stored password hash could not be verified (corrupt or unsupported hash format)", exc_info=True)
        return False


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def normalize_login(login: str) -> str:
    login = login.strip().lower()
    return login if "@" in login else f"{login}@{DEMO_EMAIL_DOMAIN}"


class LoginError(Exception):
    def __init__(self, status_code: int, message: str, retry_after: int | None = None):
        super().__init__(message)
        self.status_code, self.message, self.retry_after = status_code, message, retry_after


@dataclass
class LoginResult:
    user: AppUser
    token: str


def _ip_key(ip: str) -> str:
    return f"login:{ip}"[:64]


def login(session: Session, settings: Settings, *, email: str, password: str, ip: str, user_agent: str | None) -> LoginResult:
    now = utcnow()
    key = _ip_key(ip)
    session.execute(delete(AdminAuthFailure).where(
        col(AdminAuthFailure.client_key) == key, col(AdminAuthFailure.failed_at) < now - IP_WINDOW))
    ip_failures = session.exec(select(func.count()).select_from(AdminAuthFailure)
                               .where(AdminAuthFailure.client_key == key)).one()
    if ip_failures >= IP_MAX_FAILURES:
        session.commit()
        raise LoginError(429, "Too many failed sign-ins from this network. Wait 15 minutes, then try again.",
                         retry_after=int(IP_WINDOW.total_seconds()))

    user = session.exec(select(AppUser).where(AppUser.email == normalize_login(email))).first()
    generic = "That email and password don't match. Check both and try again."

    def fail(message: str) -> LoginError:
        session.add(AdminAuthFailure(client_key=key, failed_at=now))
        session.commit()
        return LoginError(401, message)

    if user is None:
        raise fail(generic)
    if user.status != "active":
        raise fail("This account is disabled. Ask your department admin to re-enable it.")
    if user.locked_until and as_utc(user.locked_until) > now:
        minutes = max(1, int((as_utc(user.locked_until) - now).total_seconds() // 60) + 1)
        session.commit()
        raise LoginError(423, f"This account is locked after repeated wrong passwords. Try again in {minutes} minute(s), "
                              "or ask your department admin to unlock it.", retry_after=minutes * 60)
    if not user.password_hash:
        raise fail("This account has no password set, so it can't sign in. Ask your department admin to set one.")
    if not verify_password(user.password_hash, password):
        user.failed_logins += 1
        left = settings.login_max_failures - user.failed_logins
        if left <= 0:
            lock_minutes = min(settings.login_lock_minutes * (2 ** user.lock_count), 24 * 60)
            user.locked_until = now + timedelta(minutes=lock_minutes)
            user.lock_count += 1
            user.failed_logins = 0
            session.add(user)
            raise fail(f"That email and password don't match. The account is now locked for {lock_minutes} minutes.")
        session.add(user)
        raise fail(f"That email and password don't match. {left} tries left before the account is locked for "
                   f"{min(settings.login_lock_minutes * (2 ** user.lock_count), 24 * 60)} minutes.")

    user.failed_logins = 0
    user.locked_until = None
    user.last_login_at = now
    token = secrets.token_urlsafe(32)
    session.add(user)
    session.add(AuthSession(
        id_hash=_token_hash(token), user_id=user.id, created_at=now, last_seen_at=now,
        expires_at=now + timedelta(days=settings.session_absolute_days), ip=ip[:64],
        user_agent=(user_agent or "")[:200] or None,
    ))
    session.commit()
    session.refresh(user)
    log.info("Console sign-in user_id=%s role=%s", user.id, user.role)
    return LoginResult(user=user, token=token)


def user_for_token(session: Session, settings: Settings, token: str) -> AppUser | None:
    row = session.get(AuthSession, _token_hash(token))
    if row is None or row.revoked_at is not None:
        return None
    now = utcnow()
    if as_utc(row.expires_at) <= now or now - as_utc(row.last_seen_at) > timedelta(hours=settings.session_idle_hours):
        return None
    user = session.get(AppUser, row.user_id)
    if user is None or user.status != "active":
        return None
    if now - as_utc(row.last_seen_at) > timedelta(minutes=1):
        row.last_seen_at = now
        session.add(row)
        session.commit()
    return user


def logout(session: Session, token: str) -> None:
    row = session.get(AuthSession, _token_hash(token))
    if row is not None and row.revoked_at is None:
        row.revoked_at = utcnow()
        session.add(row)
        session.commit()


def get_principal(
    request: Request,
    x_admin_pin: str | None = Header(default=None, alias="X-Admin-Pin"),
    settings: Settings = Depends(get_settings),
    session: Session = Depends(get_session),
) -> Principal:
    """Console caller: a signed-in user (session cookie) or, while enabled, the legacy shared PIN."""
    token = request.cookies.get(settings.session_cookie_name)
    if token:
        user = user_for_token(session, settings, token)
        if user is not None:
            return principal_for(session, user)
        if x_admin_pin is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Your console session has expired. Sign in again.")
    if settings.legacy_pin_enabled:
        # No cookie and no PIN is "not signed in", not a wrong PIN: never count it toward the PIN lockout
        # (the console probes /api/auth/me on every page load while signed out).
        if x_admin_pin is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED,
                                "Sign in to the console first (POST /api/auth/login with your email and password).")
        check_admin_pin(request, x_admin_pin, settings, session)  # 401/429 on a wrong or missing PIN
        return pin_principal()
    raise HTTPException(status.HTTP_401_UNAUTHORIZED,
                        "Sign in to the console first (POST /api/auth/login with your email and password).")


def require_super_admin(principal: Principal = Depends(get_principal)) -> Principal:
    if not principal.is_super_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only a super admin can do this. Ask your super admin.")
    return principal


def request_ip(request: Request, settings: Settings) -> str:
    return client_ip(request, settings)
