"""Shared secrets for the voice platform integration (env var, else generated into backend/data/, mode 0600).

- SHIKAYAT_VOICE_API_KEY: header X-Shikayat-Key on every /api/v2/voice/* tool call.
- VOICE_WEBHOOK_SECRET: header X-Shikayat-Webhook-Secret on the post-call webhook.

Print them with `uv run python -m app.voice_keys`.
"""

import logging
import secrets
import sys
from functools import lru_cache
from pathlib import Path

from app.config import Settings, get_settings
from app.secret_files import SecretFileError, load_or_create

log = logging.getLogger(__name__)


def _valid(v: str) -> bool:
    return len(v) >= 16 and v.isprintable() and " " not in v


@lru_cache
def _file_secret(path: str) -> str:
    return load_or_create(path, lambda: secrets.token_urlsafe(32), valid=_valid)


def voice_api_key(settings: Settings | None = None) -> str:
    s = settings or get_settings()
    return s.shikayat_voice_api_key or _file_secret(str(Path(s.voice_api_key_file).resolve()))


def _adopt_previous_webhook_secret_file(path: Path) -> None:
    """Keep the same webhook secret across the file rename to <dir>/.voice_webhook_secret.

    Older builds saved the secret under a different `.<prefix>_webhook_secret` name in the same folder. If the
    new file doesn't exist yet and exactly one such older file does, it is renamed in place, so the secret that
    the voice platform's event subscription already sends keeps working.
    """
    if path.exists() or not path.parent.is_dir():
        return
    older = [p for p in path.parent.glob(".*_webhook_secret") if p.name != path.name and p.is_file()]
    if len(older) != 1:
        if older:
            log.warning("Not adopting an older webhook secret file: found %s candidates in %s (%s); a new secret "
                        "will be generated", len(older), path.parent, ", ".join(sorted(p.name for p in older)))
        return
    try:
        older[0].rename(path)
    except OSError as exc:
        raise SecretFileError(
            f"Couldn't rename the existing webhook secret file {older[0]} to {path}: {exc.strerror}. "
            "Rename it by hand (or set VOICE_WEBHOOK_SECRET) and restart."
        ) from exc
    log.info("Webhook secret file renamed from %s to %s (value unchanged)", older[0].name, path.name)


@lru_cache
def _webhook_file_secret(path_str: str) -> str:
    _adopt_previous_webhook_secret_file(Path(path_str))
    return _file_secret(path_str)


def webhook_secret(settings: Settings | None = None) -> str:
    s = settings or get_settings()
    return s.voice_webhook_secret or _webhook_file_secret(str(Path(s.voice_webhook_secret_file).resolve()))


def announce(settings: Settings | None = None) -> None:
    s = settings or get_settings()
    lines = []
    if not s.shikayat_voice_api_key:
        voice_api_key(s)
        lines.append(f"  Voice-tool key (X-Shikayat-Key): saved in {Path(s.voice_api_key_file).resolve()}")
    if not s.voice_webhook_secret:
        webhook_secret(s)
        lines.append(f"  Voice webhook secret (X-Shikayat-Webhook-Secret): saved in "
                     f"{Path(s.voice_webhook_secret_file).resolve()}")
    if lines:
        print("\n" + "\n".join(lines) + "\n  Print them with: uv run python -m app.voice_keys\n", file=sys.stderr, flush=True)


if __name__ == "__main__":
    st = get_settings()
    print(f"X-Shikayat-Key:             {voice_api_key(st)}")
    print(f"X-Shikayat-Webhook-Secret:  {webhook_secret(st)}")
