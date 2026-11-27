"""SQLite engine and session setup (SQLModel)."""

from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import Engine, inspect, text
from sqlmodel import Session, SQLModel, create_engine

from app.config import get_settings


def _ensure_sqlite_dir(url: str) -> None:
    prefix = "sqlite:///"
    if url.startswith(prefix) and ":memory:" not in url:
        Path(url[len(prefix):]).parent.mkdir(parents=True, exist_ok=True)


def make_engine(url: str) -> Engine:
    _ensure_sqlite_dir(url)
    # check_same_thread=False lets FastAPI's threadpool share the connection pool.
    return create_engine(url, connect_args={"check_same_thread": False})


engine = make_engine(get_settings().database_url)


# Columns added after a table first shipped. create_all() creates missing tables but never alters
# existing ones, so these are added in place. Each entry: (table, column, SQL type, extra DDL or None).
_ADDED_COLUMNS: list[tuple[str, str, str, str | None]] = [
    ("complaint", "conversation_id", "VARCHAR(32)",
     "CREATE UNIQUE INDEX IF NOT EXISTS ix_complaint_conversation_id ON complaint (conversation_id)"),
    ("conversation", "pending", "JSON", None),
]


def init_db(bind: Engine | None = None) -> None:
    """Create missing tables, then add columns introduced by later milestones (SQLite only)."""
    import app.models  # noqa: F401  (registers tables on SQLModel.metadata)

    bind = bind or engine
    SQLModel.metadata.create_all(bind)
    _add_missing_columns(bind)


def _add_missing_columns(bind: Engine) -> None:
    insp = inspect(bind)
    tables = set(insp.get_table_names())
    with bind.begin() as conn:
        for table, column, sql_type, extra in _ADDED_COLUMNS:
            if table not in tables:
                continue
            existing = {c["name"] for c in insp.get_columns(table)}
            if column not in existing:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {sql_type}"))
            if extra:
                conn.execute(text(extra))


def get_session() -> Iterator[Session]:
    with Session(engine) as session:
        yield session


def db_is_healthy(session: Session) -> bool:
    try:
        session.exec(text("SELECT 1"))  # type: ignore[call-overload]
        return True
    except Exception:
        return False
