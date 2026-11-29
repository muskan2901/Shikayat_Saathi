"""Named demo console accounts. Passwords are random, generated on first start and saved in
backend/data/.demo_accounts (git-ignored, mode 0600). Print them with:

    uv run python -m app.demo_accounts
"""

import json
import secrets
import sys
from dataclasses import dataclass
from pathlib import Path

from sqlmodel import Session, select

from app.auth import DEMO_EMAIL_DOMAIN, hash_password
from app.config import Settings, get_settings
from app.console_models import AppUser, UserScope
from app.phone import protect
from app.secret_files import write_private
from app.seed.national import office_by_key


@dataclass(frozen=True)
class DemoAccount:
    handle: str
    name: str
    role: str
    designation: str
    office_key: str | None = None
    head: bool = False
    # (department, level, state, district, area)
    scopes: tuple[tuple[str | None, str, int | None, int | None, int | None], ...] = ()


E, M, W = "electricity", "municipal", "water"
ACCOUNTS = (
    DemoAccount("superadmin", "Super Admin (demo)", "super_admin", "National control room"),
    DemoAccount("mp.electricity.admin", "Kavita Rao", "dept_admin", "Electricity nodal officer, Madhya Pradesh",
                scopes=((E, "state", 23, None, None),)),
    DemoAccount("mh.municipal.admin", "Sandeep Patil", "dept_admin", "Urban development nodal officer, Maharashtra",
                scopes=((M, "state", 27, None, None),)),
    DemoAccount("indore.electricity.head", "Anil Jain", "officer", "Executive Engineer, Indore City Circle",
                "office:electricity:district:435", head=True, scopes=((E, "district", 23, 435, None),)),
    DemoAccount("indore.electricity.ravi", "Ravi Kumar", "officer", "Junior Engineer, Vijay Nagar & Palasia",
                "office:electricity:district:435",
                scopes=((E, "area", 23, 435, 9000371), (E, "area", 23, 435, 9000373))),
    DemoAccount("indore.electricity.sita", "Sita Sharma", "officer", "Assistant Engineer, Indore",
                "office:electricity:district:435", scopes=((E, "district", 23, 435, None),)),
    DemoAccount("indore.municipal.head", "Meena Joshi", "officer", "Zonal Officer, Indore Municipal Corporation",
                "office:municipal:district:435", head=True, scopes=((M, "district", 23, 435, None),)),
    DemoAccount("indore.municipal.imran", "Imran Khan", "officer", "Ward Officer, Indore",
                "office:municipal:district:435", scopes=((M, "district", 23, 435, None),)),
    DemoAccount("indore.water.head", "Rajesh Patel", "officer", "Executive Engineer, Indore Water Works",
                "office:water:district:435", head=True, scopes=((W, "district", 23, 435, None),)),
    DemoAccount("indore.water.pooja", "Pooja Verma", "officer", "Assistant Engineer, Bhagirathpura",
                "office:water:district:435", scopes=((W, "area", 23, 435, 9000372),)),
    DemoAccount("bhopal.electricity.officer", "Arjun Singh", "officer", "Assistant Engineer, Bhopal",
                "office:electricity:district:416", scopes=((E, "district", 23, 416, None),)),
    DemoAccount("pune.municipal.officer", "Neha Kulkarni", "officer", "Ward Officer, Pune",
                "office:municipal:district:521", scopes=((M, "district", 27, 521, None),)),
    DemoAccount("lucknow.water.officer", "Amit Srivastava", "officer", "Assistant Engineer, Lucknow Jal Kal",
                "office:water:district:162", scopes=((W, "district", 9, 162, None),)),
)


def email_for(handle: str) -> str:
    return f"{handle}@{DEMO_EMAIL_DOMAIN}"


def read_file(settings: Settings | None = None) -> dict[str, str]:
    path = Path((settings or get_settings()).demo_accounts_file)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path} is not valid JSON. Delete it to regenerate demo passwords.") from exc
    return {k: v for k, v in data.items() if isinstance(v, str)}


def seed_demo_accounts(session: Session, settings: Settings | None = None) -> list[str]:
    """Create missing demo accounts; (re)generate any password missing from the file. Returns created emails."""
    settings = settings or get_settings()
    passwords = read_file(settings)
    changed = False
    created: list[str] = []
    for acc in ACCOUNTS:
        email = email_for(acc.handle)
        office = office_by_key(session, acc.office_key) if acc.office_key else None
        user = session.exec(select(AppUser).where(AppUser.email == email)).first()
        if user is None:
            user = AppUser(email=email, name=acc.name, role=acc.role, designation=acc.designation,
                           office_id=office.id if office else None, demo_account=True,
                           seed_key=f"demo:{acc.handle}")
            session.add(user)
            session.flush()
            for dept, level, st, dist, area in acc.scopes:
                session.add(UserScope(user_id=user.id, department_code=dept, level=level, state_code=st,
                                      district_code=dist, area_code=area))
            created.append(email)
            passwords.pop(email, None)
        if email not in passwords:
            passwords[email] = secrets.token_urlsafe(9)
            user.password_hash = hash_password(passwords[email])
            changed = True
        if settings.demo_officer_phone and acc.role != "super_admin" and not user.phone_enc:
            p = protect(settings.demo_officer_phone)
            user.phone_enc, user.phone_hash, user.phone_last4 = p.enc, p.hash, p.last4
        if acc.head and office is not None and office.head_user_id != user.id:
            old = session.get(AppUser, office.head_user_id) if office.head_user_id else None
            if old is not None and old.seed_key and old.seed_key.startswith("head:"):
                old.status = "disabled"  # placeholder head replaced by a named demo account
                session.add(old)
            office.head_user_id = user.id
            session.add(office)
        session.add(user)
    if changed:
        write_private(settings.demo_accounts_file, json.dumps(passwords, indent=2) + "\n")
    session.commit()
    return created


def public_demo_logins(settings: Settings | None = None) -> list[dict[str, str]]:
    """Demo logins for the sign-in page, in ACCOUNTS order (super admin first). Empty until they're generated."""
    passwords = read_file(settings)
    return [{"username": a.handle, "password": passwords[email_for(a.handle)], "name": a.name, "role": a.role,
             "designation": a.designation} for a in ACCOUNTS if email_for(a.handle) in passwords]


def credentials_table(settings: Settings | None = None) -> str | None:
    """The demo logins as a printable table, or None if they haven't been generated yet."""
    settings = settings or get_settings()
    accounts = read_file(settings)
    if not accounts:
        return None
    roles = {email_for(a.handle): (a.role, a.designation) for a in ACCOUNTS}
    lines = ["Demo console accounts (SIMULATED data only). Sign in at /admin with email (or the part before @) "
             "+ password.", ""]
    for email, pw in accounts.items():
        role, desc = roles.get(email, ("?", ""))
        lines.append(f"  {email:45} {pw:16} {role:12} {desc}")
    return "\n".join(lines)


def announce(settings: Settings | None = None) -> None:
    """Print the demo logins to the server console on startup (local demo data only; never logged per request)."""
    settings = settings or get_settings()
    table = credentials_table(settings)
    if table is None:
        return
    path = Path(settings.demo_accounts_file).resolve()
    print(f"\n{table}\n\n  Saved in {path} (git-ignored). Print again with: make demo-logins "
          f"(Docker: docker compose exec backend python -m app.demo_accounts)\n", file=sys.stderr, flush=True)


def main() -> int:
    settings = get_settings()
    table = credentials_table(settings)
    if table is None:
        print(f"No demo accounts yet ({settings.demo_accounts_file} is missing). Start the API once "
              "(make dev / make backend / docker compose up) to create them.", file=sys.stderr)
        return 1
    print(table)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
