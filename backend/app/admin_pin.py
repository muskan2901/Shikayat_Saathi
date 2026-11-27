"""Where the admin PIN comes from. No PIN is ever committed to the repository.

1. ADMIN_PIN (environment or .env) if set.
2. Otherwise a random 6-digit PIN, generated on first use and saved to ADMIN_PIN_FILE
   (default backend/data/.admin_pin, git-ignored, owner-read/write only). It stays the same across
   restarts and workers. Print it with `make admin-pin` (or `python -m app.admin_pin`).
"""

import os
import secrets
import sys
from functools import lru_cache
from pathlib import Path

from app.config import Settings, get_settings


def _valid(pin: str) -> bool:
    return 4 <= len(pin) <= 64 and pin.isprintable() and not pin.isspace()


@lru_cache
def _generated_pin(path_str: str) -> str:
    path = Path(path_str)
    if path.exists():
        pin = path.read_text(encoding="utf-8").strip()
        if _valid(pin):
            return pin
    path.parent.mkdir(parents=True, exist_ok=True)
    pin = f"{secrets.randbelow(1_000_000):06d}"
    try:
        # O_EXCL: if two workers race, exactly one creates the file and the other reads it.
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        existing = path.read_text(encoding="utf-8").strip()
        if _valid(existing):
            return existing
        path.unlink()
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(pin + "\n")
    return pin


def resolve_admin_pin(settings: Settings | None = None) -> str:
    settings = settings or get_settings()
    if settings.admin_pin:
        return settings.admin_pin
    return _generated_pin(str(Path(settings.admin_pin_file).resolve()))


def pin_source(settings: Settings | None = None) -> str:
    settings = settings or get_settings()
    return "ADMIN_PIN" if settings.admin_pin else str(Path(settings.admin_pin_file).resolve())


def announce(settings: Settings | None = None) -> None:
    """Tell the operator (server console only) where the PIN is. Never logged per request."""
    settings = settings or get_settings()
    if settings.admin_pin:
        if len(settings.admin_pin) < 6:
            print("WARNING: ADMIN_PIN is shorter than 6 characters; use a longer PIN for shared demos.",
                  file=sys.stderr)
        return
    pin = resolve_admin_pin(settings)
    print(
        f"\n  Admin console PIN: {pin}\n"
        f"  (generated and saved in {pin_source(settings)}; set ADMIN_PIN to choose your own)\n",
        file=sys.stderr,
        flush=True,
    )


if __name__ == "__main__":
    s = get_settings()
    print(resolve_admin_pin(s))
    print(f"source: {pin_source(s)}", file=sys.stderr)
