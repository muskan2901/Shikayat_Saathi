"""SQLite engine and session setup (SQLModel)."""

import logging
import re
from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import Connection, Engine, inspect, text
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
log = logging.getLogger(__name__)


# Columns added after a table first shipped. create_all() creates missing tables but never alters
# existing ones, so these are added in place. Each entry: (table, column, SQL type, extra DDL or None).
_ADDED_COLUMNS: list[tuple[str, str, str, str | None]] = [
    ("complaint", "conversation_id", "VARCHAR(32)",
     "CREATE UNIQUE INDEX IF NOT EXISTS ix_complaint_conversation_id ON complaint (conversation_id)"),
    ("conversation", "pending", "JSON", None),
    # National console (docs/plan/02 §1.4), all nullable.
    ("complaint", "department_code", "VARCHAR(32)", "CREATE INDEX IF NOT EXISTS ix_complaint_department_code ON complaint (department_code)"),
    ("complaint", "state_code", "INTEGER", "CREATE INDEX IF NOT EXISTS ix_complaint_state_code ON complaint (state_code)"),
    ("complaint", "district_code", "INTEGER", "CREATE INDEX IF NOT EXISTS ix_complaint_district_code ON complaint (district_code)"),
    ("complaint", "area_code", "INTEGER", "CREATE INDEX IF NOT EXISTS ix_complaint_area_code ON complaint (area_code)"),
    ("complaint", "pincode", "VARCHAR(6)", None),
    ("complaint", "location_text", "VARCHAR(300)", None),
    ("complaint", "landmark_text", "VARCHAR(200)", None),
    ("complaint", "office_id", "INTEGER", "CREATE INDEX IF NOT EXISTS ix_complaint_office_id ON complaint (office_id)"),
    ("complaint", "routing_level", "VARCHAR(16)", None),
    ("complaint", "primary_assignee_id", "VARCHAR(32)", "CREATE INDEX IF NOT EXISTS ix_complaint_primary_assignee_id ON complaint (primary_assignee_id)"),
    ("complaint", "ack_due_at", "DATETIME", None),
    ("complaint", "first_action_due_at", "DATETIME", None),
    ("complaint", "sla_due_at", "DATETIME", "CREATE INDEX IF NOT EXISTS ix_complaint_sla_due_at ON complaint (sla_due_at)"),
    ("complaint", "sla_breached_at", "DATETIME", None),
    ("complaint", "acknowledged_at", "DATETIME", None),
    ("complaint", "first_action_at", "DATETIME", None),
    ("complaint", "resolved_at", "DATETIME", None),
    ("complaint", "terminal_at", "DATETIME", None),
    ("complaint", "last_officer_update_at", "DATETIME", None),
    ("complaint", "source", "VARCHAR(8)", None),
    ("complaint", "language_code", "VARCHAR(12)", None),
    ("complaint", "provider_call_id", "VARCHAR(80)", "CREATE INDEX IF NOT EXISTS ix_complaint_provider_call_id ON complaint (provider_call_id)"),
    ("complaint", "idempotency_key", "VARCHAR(160)", None),
    ("complaint", "idempotency_hash", "VARCHAR(64)", None),
    ("complaint", "caller_phone_enc", "VARCHAR(200)", None),
    ("complaint", "caller_phone_hash", "VARCHAR(64)", "CREATE INDEX IF NOT EXISTS ix_complaint_caller_phone_hash ON complaint (caller_phone_hash)"),
    ("complaint", "caller_phone_last4", "VARCHAR(4)", None),
    ("complaint", "summary_en", "VARCHAR(500)", None),
    ("complaint", "fields", "JSON", None),
    ("complaint", "urgency_flags", "JSON", None),
    ("complaint", "idempotency_key", "VARCHAR(160)", "CREATE UNIQUE INDEX IF NOT EXISTS uq_complaint_idempotency_key ON complaint (idempotency_key)"),
    ("statusevent", "actor_user_id", "VARCHAR(32)", None),
    ("statusevent", "actor_kind", "VARCHAR(16)", None),
    ("statusevent", "citizen_visible", "BOOLEAN", None),
]


# Columns renamed to vendor-neutral names. Older databases hold them as `<prefix>_call_id` / `<prefix>_bridge_id`
# with a single-word provider prefix. Each entry: (table, new column, old-name pattern).
_RENAMED_COLUMNS: list[tuple[str, str, re.Pattern[str]]] = [
    (table, "provider_call_id", re.compile(r"^[a-z]+_call_id$"))
    for table in ("complaint", "citizen_followup", "call_record", "notification_outbox", "followup_attempt")
] + [("call_bridge", "provider_bridge_id", re.compile(r"^[a-z]+_bridge_id$"))]


def init_db(bind: Engine | None = None) -> None:
    """Create missing tables, rename legacy columns, then add columns introduced by later milestones (SQLite only)."""
    import app.models  # noqa: F401  (registers tables on SQLModel.metadata)

    bind = bind or engine
    SQLModel.metadata.create_all(bind)
    _rename_legacy_columns(bind)
    _add_missing_columns(bind)
    _neutralise_stored_labels(bind)


def _rename_legacy_columns(bind: Engine) -> None:
    """Idempotent: rename each legacy provider-prefixed column (and its indexes) in place, keeping the data."""
    insp = inspect(bind)
    tables = set(insp.get_table_names())
    with bind.begin() as conn:
        for table, new, old_pattern in _RENAMED_COLUMNS:
            if table not in tables:
                continue
            existing = {c["name"] for c in insp.get_columns(table)}
            old = sorted(c for c in existing if c != new and old_pattern.match(c))
            if not old:
                continue
            if len(old) > 1:
                raise RuntimeError(f"Can't rename the call-id column of table {table}: it has several candidate "
                                   f"columns {old}. Rename the right one to {new} by hand and restart.")
            indexes = conn.execute(
                text("SELECT name, sql FROM sqlite_master WHERE type = 'index' AND tbl_name = :t AND sql IS NOT NULL"),
                {"t": table}).all()
            if new in existing:
                # Both exist (the new column was added empty before this rename ran): move the values, drop the old.
                _merge_into_new_column(conn, table, old[0], new, [n for n, _ in indexes if old[0] in n])
                continue
            conn.execute(text(f'ALTER TABLE "{table}" RENAME COLUMN "{old[0]}" TO "{new}"'))
            # SQLite rewrites index definitions to the new column name but keeps the index names: rename those too.
            for name, sql in indexes:
                if old[0] in name:
                    conn.execute(text(f'DROP INDEX "{name}"'))
                    conn.execute(text(sql.replace(old[0], new)))
            log.info("Renamed column %s.%s to %s (data kept)", table, old[0], new)


def _merge_into_new_column(conn: Connection, table: str, old: str, new: str, old_indexes: list[str]) -> None:
    conflicts = conn.execute(text(
        f'SELECT COUNT(*) FROM "{table}" WHERE "{old}" IS NOT NULL AND "{new}" IS NOT NULL AND "{old}" != "{new}"'
    )).scalar_one()
    if conflicts:
        raise RuntimeError(f"Can't merge {table}.{old} into {table}.{new}: {conflicts} rows hold different values in "
                           "the two columns. Resolve them by hand (keep the right value in the new column) and restart.")
    moved = conn.execute(text(f'UPDATE "{table}" SET "{new}" = "{old}" WHERE "{new}" IS NULL AND "{old}" IS NOT NULL'))
    for name in old_indexes:
        conn.execute(text(f'DROP INDEX "{name}"'))
    conn.execute(text(f'ALTER TABLE "{table}" DROP COLUMN "{old}"'))
    log.info("Moved %s values from %s.%s into %s and dropped the old column", moved.rowcount, table, old, new)


def _neutralise_stored_labels(bind: Engine) -> None:
    """Idempotent: rewrite stored labels written by older builds that named the voice vendor."""
    tables = set(inspect(bind).get_table_names())
    with bind.begin() as conn:
        if "statusevent" in tables:
            conn.execute(text("UPDATE statusevent SET note = 'Simulated complaint filed by voice' "
                              "WHERE note LIKE 'Simulated complaint filed by voice (%)'"))
        if "call_record" in tables:
            conn.execute(text(
                "UPDATE call_record SET raw_webhook_redacted = json_set(raw_webhook_redacted, '$.source', 'call_sync') "
                "WHERE json_valid(raw_webhook_redacted) AND json_extract(raw_webhook_redacted, '$.source') LIKE '%\\_sync' "
                "ESCAPE '\\' AND json_extract(raw_webhook_redacted, '$.source') != 'call_sync'"))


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
