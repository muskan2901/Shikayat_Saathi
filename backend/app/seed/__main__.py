"""Seed or reset demo data.

    python -m app.seed                 add missing sample complaints (safe, idempotent)
    python -m app.seed --reset         DELETE all complaints and conversations, then reseed.
                                       Asks you to type RESET; makes a backup first.
    python -m app.seed --reset --yes   same, without the prompt (for scripts)

The admin PIN file is never touched.
"""

import argparse
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

from sqlalchemy import Engine
from sqlmodel import Session, SQLModel, func, select

from app.config import get_settings
from app.db import init_db, make_engine
from app.models import Complaint, Conversation
from app.demo_accounts import seed_demo_accounts
from app.seed import seed
from app.seed.backfill import backfill
from app.seed.demo_complaints import seed_demo_complaints
from app.seed.national import seed_reference

CONFIRM_WORD = "RESET"


def _sqlite_path(url: str) -> Path | None:
    prefix = "sqlite:///"
    if url.startswith(prefix) and ":memory:" not in url and url != "sqlite://":
        return Path(url[len(prefix):])
    return None


def backup(url: str, backup_dir: Path | None = None) -> Path | None:
    """Consistent copy via SQLite's online backup API (safe while the app is running)."""
    db = _sqlite_path(url)
    if db is None or not db.exists():
        return None
    target_dir = backup_dir or db.parent / "backups"
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"{db.stem}-{datetime.now():%Y%m%d-%H%M%S-%f}.db"
    with sqlite3.connect(db) as src, sqlite3.connect(target) as dst:
        src.backup(dst)
    return target


def counts(engine: Engine) -> tuple[int, int]:
    with Session(engine) as s:
        return (s.exec(select(func.count()).select_from(Complaint)).one(),
                s.exec(select(func.count()).select_from(Conversation)).one())


def seed_everything(engine: Engine) -> int:
    """Reference data (geography, departments, offices, demo accounts), legacy samples, demo complaints, backfill."""
    with Session(engine) as s:
        seed_reference(s)
        seed_demo_accounts(s)
        n = seed(s)
        if get_settings().seed_demo_complaints:
            n += seed_demo_complaints(s)
        backfill(s)
        return n


def reset(engine: Engine) -> int:
    import app.models  # noqa: F401  (all tables registered)

    SQLModel.metadata.drop_all(engine)
    init_db(engine)
    return seed_everything(engine)


def main(argv: list[str] | None = None, *, url: str | None = None, stdin=None, stdout=None) -> int:
    stdin, stdout = stdin or sys.stdin, stdout or sys.stdout
    parser = argparse.ArgumentParser(prog="python -m app.seed", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reset", action="store_true", help="delete all demo data and reseed")
    parser.add_argument("--yes", action="store_true", help="skip the confirmation prompt (with --reset)")
    args = parser.parse_args(argv)

    url = url or get_settings().database_url
    engine = make_engine(url)
    try:
        init_db(engine)
        if not args.reset:
            n = seed_everything(engine)
            print(f"Seeded {n} new sample complaint(s). Existing data was not changed.", file=stdout)
            return 0

        complaints, conversations = counts(engine)
        print(f"This will DELETE {complaints} complaint(s) and {conversations} conversation(s) in {url}", file=stdout)
        if not args.yes:
            if not stdin.isatty():
                print("Refusing to reset without confirmation. Re-run with --yes to confirm.", file=stdout)
                return 2
            print(f"Type {CONFIRM_WORD} to continue: ", end="", file=stdout, flush=True)
            if stdin.readline().strip() != CONFIRM_WORD:
                print("Cancelled. Nothing was deleted.", file=stdout)
                return 1

        saved = backup(url)
        if saved:
            print(f"Backup saved to {saved}", file=stdout)
        n = reset(engine)
        print(f"Reset complete: {n} sample complaint(s) loaded. All tickets are simulated.", file=stdout)
        return 0
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
