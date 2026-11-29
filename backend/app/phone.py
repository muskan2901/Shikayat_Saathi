"""Citizen and officer phone numbers: encrypted at rest, HMAC hash for lookup, last 4 digits for display.

No console response ever carries a phone number. Only the dialer path (masked calling, outbound notifications)
decrypts, just before handing the number to the voice platform, and never logs it.
"""

import base64
import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass
from functools import lru_cache

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.config import Settings, get_settings
from app.secret_files import load_or_create

_IN_MOBILE = re.compile(r"^(?:\+?91|0)?([6-9]\d{9})$")
_E164 = re.compile(r"^\+[1-9]\d{7,14}$")


class PhoneFormatError(ValueError):
    pass


class PhoneDecryptError(Exception):
    pass


def normalize_phone(value: str) -> str:
    """Indian mobile in any common form → +91XXXXXXXXXX; other E.164 numbers are kept as given."""
    digits = re.sub(r"[\s\-().]", "", value or "")
    m = _IN_MOBILE.match(digits)
    if m:
        return f"+91{m.group(1)}"
    if _E164.match(digits):
        return digits
    raise PhoneFormatError("must be a 10-digit Indian mobile number or an E.164 number like +919000000001")


def _valid_key(value: str) -> bool:
    try:
        return len(base64.urlsafe_b64decode(value.encode())) == 32
    except (ValueError, TypeError):
        return False


@lru_cache
def _master_key(env_value: str | None, path: str) -> bytes:
    if env_value:
        if not _valid_key(env_value):
            raise PhoneFormatError("PHONE_ENCRYPTION_KEY must be urlsafe base64 of exactly 32 bytes")
        raw = env_value
    else:
        raw = load_or_create(path, lambda: base64.urlsafe_b64encode(secrets.token_bytes(32)).decode(), valid=_valid_key)
    return base64.urlsafe_b64decode(raw.encode())


def _keys(settings: Settings | None = None) -> tuple[bytes, bytes]:
    s = settings or get_settings()
    master = _master_key(s.phone_encryption_key, s.phone_key_file)
    enc = hmac.new(master, b"shikayat-phone-enc-v1", hashlib.sha256).digest()
    pepper = hmac.new(master, b"shikayat-phone-hash-v1", hashlib.sha256).digest()
    return enc, pepper


def phone_hash(phone: str) -> str:
    _, pepper = _keys()
    return hmac.new(pepper, normalize_phone(phone).encode(), hashlib.sha256).hexdigest()


def encrypt_phone(phone: str) -> str:
    enc, _ = _keys()
    nonce = secrets.token_bytes(12)
    ct = AESGCM(enc).encrypt(nonce, normalize_phone(phone).encode(), b"phone")
    return "v1:" + base64.urlsafe_b64encode(nonce + ct).decode()


def decrypt_phone(token: str) -> str:
    enc, _ = _keys()
    if not token or not token.startswith("v1:"):
        raise PhoneDecryptError("Stored phone ciphertext has an unknown format.")
    blob = base64.urlsafe_b64decode(token[3:].encode())
    try:
        return AESGCM(enc).decrypt(blob[:12], blob[12:], b"phone").decode()
    except InvalidTag as exc:
        raise PhoneDecryptError(
            "Couldn't decrypt the stored phone number: the phone key changed since it was saved. "
            "Restore the original PHONE_ENCRYPTION_KEY / backend/data/.phone_key."
        ) from exc


@dataclass(frozen=True)
class PhoneFields:
    enc: str
    hash: str
    last4: str


def protect(phone: str) -> PhoneFields:
    normalized = normalize_phone(phone)
    return PhoneFields(enc=encrypt_phone(normalized), hash=phone_hash(normalized), last4=normalized[-4:])


def mask(last4: str | None, country: str = "+91") -> str | None:
    """Display form, e.g. "+91 ••••• ••210". Shows only the last 3 digits."""
    if not last4:
        return None
    return f"{country} ••••• ••{last4[-3:]}"
