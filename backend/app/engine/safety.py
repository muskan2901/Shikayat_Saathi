"""Deterministic safety checks. Kept outside the AI provider so they never depend on a model.

Runs on every citizen message before anything else, so urgent advice is never delayed by
information collection.
"""

import re
from enum import StrEnum

from app.ai.parsers import L, R, tails
from app.services.priority import is_safety_hazard


class SafetyFlag(StrEnum):
    HAZARD = "hazard"  # live wire, open manhole, electrocution risk
    EMERGENCY = "emergency"  # injury or immediate danger to life
    CYBER_FRAUD = "cyber_fraud"  # money lost to fraud: 1930 + cybercrime.gov.in
    SENSITIVE = "sensitive"  # citizen typed an OTP / PIN / card number


_ELECTROCUTION = re.compile(
    tails(rf"{L}(?:electrocut\w*|current\s+(?:lag|laga|lagi|maar|aa)\w*|करंट|bijli\s+ka\s+(?:jhatka|jhataka)"
    rf"|spark\w*|sparking|chingari|चिंगारी|short\s*circuit){R}"),
    re.IGNORECASE,
)
_EMERGENCY = re.compile(
    tails(rf"{L}(?:injur\w*|hurt|bleeding|unconscious|fire|aag\s+lag\w*|accident|behosh|khoon|ghayal|chot\s+lag\w*"
    rf"|(?:fell|fallen|gir\s+gaya|gir\s+gayi|gir\s+gaye)(?:\s+(?:in|into|down))?|danger\s+to\s+life|jaan\s+ka\s+khatra"
    rf"|life\s+threat\w*|threaten\w*|जख्मी|घायल|आग|बेहोश|खून|दुर्घटना|गिर\s+गया|गिर\s+गई|जान\s+का\s+खतरा){R}"),
    re.IGNORECASE,
)
_MONEY_LOST = re.compile(
    tails(rf"{L}(?:fraud\w*|scam\w*|thag\w*|(?:paise|paisa|rupaye|rupees|money)\s+(?:kat|cut|nikal|chale|debit)\w*"
          rf"|debited|unauthori[sz]ed|फ्रॉड|ठगी|धोखाधड़ी|(?:पैसे|रुपये|रुपए)\s+(?:कट|निकल)\w*){R}"),
    re.IGNORECASE,
)

# OTP / PIN / password followed by digits, and 13-19 digit card numbers.
_SECRET_AFTER_KEYWORD = re.compile(
    r"(?i)((?:otp|o\.t\.p|m?pin|upi\s*pin|atm\s*pin|password|passcode|cvv|ओटीपी|पिन|पासवर्ड)\D{0,20}?)(\d[\d\s-]{2,10}\d)"
)
_CARD_NUMBER = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")
REDACTED = "[REDACTED]"


def redact_sensitive(text: str) -> tuple[str, bool]:
    redacted = _SECRET_AFTER_KEYWORD.sub(lambda m: m.group(1) + REDACTED, text)
    redacted = _CARD_NUMBER.sub(REDACTED, redacted)
    return redacted, redacted != text


def detect(text: str, *, category: str | None = None) -> set[SafetyFlag]:
    flags: set[SafetyFlag] = set()
    if is_safety_hazard(text) or _ELECTROCUTION.search(text):
        flags.add(SafetyFlag.HAZARD)
    if _EMERGENCY.search(text):
        flags.add(SafetyFlag.EMERGENCY)
    if category == "cyber_fraud" or _MONEY_LOST.search(text):
        flags.add(SafetyFlag.CYBER_FRAUD)
    return flags


# Display order: most urgent first. HAZARD already includes the 112 advice.
ORDER = (SafetyFlag.HAZARD, SafetyFlag.EMERGENCY, SafetyFlag.CYBER_FRAUD, SafetyFlag.SENSITIVE)
