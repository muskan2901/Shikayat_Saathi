"""Admin access control for the demo.

PROTOTYPE AUTHENTICATION: one shared PIN sent as X-Admin-Pin. There are no user accounts, so every
change is recorded as "admin" (or whatever `changed_by` the client sends). Not suitable for real use.

Brute-force protection: after MAX_FAILURES wrong PINs from one client within WINDOW, that client gets
429 until the window passes. Failures are stored in the database, so every worker process shares the
count and it survives restarts. The client is the TCP peer, unless the peer is a configured trusted
proxy (TRUSTED_PROXIES); only then is X-Forwarded-For used.
"""

import secrets
from datetime import timedelta
from ipaddress import IPv4Address, IPv6Address, ip_address

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import delete
from sqlmodel import Session, col, func, select

from app.admin_pin import resolve_admin_pin
from app.config import Settings, get_settings
from app.db import get_session
from app.domain import utcnow
from app.models import AdminAuthFailure

MAX_FAILURES = 10
WINDOW = timedelta(minutes=5)


def _parse(value: str) -> IPv4Address | IPv6Address | None:
    try:
        return ip_address(value.strip().strip("[]"))
    except ValueError:
        return None


def client_ip(request: Request, settings: Settings) -> str:
    """The client address for rate limiting.

    X-Forwarded-For is attacker-controlled unless it was written by our own proxy, so it is read only
    when the direct peer is trusted. The chain is walked right to left, skipping trusted proxies; the
    first untrusted address is the client. Anything unparseable stops the walk.
    """
    peer = request.client.host if request.client else "unknown"
    trusted = settings.trusted_proxy_networks
    peer_ip = _parse(peer)
    if not trusted or peer_ip is None or not any(peer_ip in n for n in trusted):
        return peer

    chain = [h for header in request.headers.getlist("x-forwarded-for") for h in header.split(",")]
    client = peer
    for hop in reversed(chain):
        hop_ip = _parse(hop)
        if hop_ip is None:
            break
        client = str(hop_ip)
        if not any(hop_ip in n for n in trusted):
            break
    return client


def require_admin(
    request: Request,
    x_admin_pin: str | None = Header(default=None, alias="X-Admin-Pin"),
    settings: Settings = Depends(get_settings),
    session: Session = Depends(get_session),
) -> None:
    if not settings.legacy_pin_enabled:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="The shared admin PIN is turned off (LEGACY_PIN_ENABLED=false). Sign in with your console account.",
        )
    check_admin_pin(request, x_admin_pin, settings, session)


def check_admin_pin(request: Request, x_admin_pin: str | None, settings: Settings, session: Session) -> None:
    """Validate the shared PIN with the DB-backed lockout. Raises 401/429."""
    key = client_ip(request, settings)[:64]
    now = utcnow()
    cutoff = now - WINDOW
    session.execute(delete(AdminAuthFailure).where(col(AdminAuthFailure.failed_at) < cutoff))
    recent = session.exec(
        select(func.count(), func.min(AdminAuthFailure.failed_at)).where(AdminAuthFailure.client_key == key)
    ).one()
    count, oldest = recent

    if count >= MAX_FAILURES:
        session.commit()
        oldest_utc = oldest.replace(tzinfo=now.tzinfo) if oldest.tzinfo is None else oldest
        retry = max(1, int((oldest_utc + WINDOW - now).total_seconds()) + 1)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many incorrect PIN attempts. Try again later.",
            headers={"Retry-After": str(retry)},
        )

    expected = resolve_admin_pin(settings)
    ok = x_admin_pin is not None and secrets.compare_digest(x_admin_pin.encode(), expected.encode())
    if not ok:
        session.add(AdminAuthFailure(client_key=key, failed_at=now))
        session.commit()
        # Static message: never echo the submitted PIN.
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin PIN missing or incorrect (send X-Admin-Pin header)",
        )
    if count:
        session.execute(delete(AdminAuthFailure).where(AdminAuthFailure.client_key == key))
    session.commit()
