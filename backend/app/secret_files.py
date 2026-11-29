"""Load-or-generate small secrets kept in backend/data/ (git-ignored, owner read/write only).

Same pattern as the admin PIN (app/admin_pin.py): an environment variable wins; otherwise a random value is
generated on first use and saved with O_EXCL so concurrent workers agree on one value.
"""

import os
from collections.abc import Callable
from pathlib import Path


class SecretFileError(Exception):
    """A secret file exists but can't be read or holds an invalid value."""


def load_or_create(path_str: str, generate: Callable[[], str], *, valid: Callable[[str], bool]) -> str:
    path = Path(path_str).resolve()
    if path.exists():
        value = path.read_text(encoding="utf-8").strip()
        if valid(value):
            return value
        raise SecretFileError(
            f"The secret file {path} exists but its content is not valid. Delete the file to generate a new value "
            "(data encrypted with an old key can no longer be read), or fix its content."
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    value = generate()
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        existing = path.read_text(encoding="utf-8").strip()
        if valid(existing):
            return existing
        raise SecretFileError(f"Another process created {path} with an invalid value. Delete it and restart.") from None
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(value + "\n")
    return value


def write_private(path_str: str, content: str) -> None:
    """Replace a private file atomically, keeping mode 0600."""
    path = Path(path_str).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(content)
    os.replace(tmp, path)
    os.chmod(path, 0o600)
