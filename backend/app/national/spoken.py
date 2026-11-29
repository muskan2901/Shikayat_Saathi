"""Short Hindi / English phrases the voice agent reads out (ticket suffix, due time, status)."""

import re
from datetime import datetime, timedelta

from app.domain import IST, as_utc, utcnow

HI_MONTHS = ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"]

STATUS_SPOKEN = {
    "new": ("आपकी शिकायत दर्ज है और विभाग तक पहुँचाई जा रही है।", "Your complaint is registered and is being sent to the department."),
    "acknowledged": ("विभाग ने आपकी शिकायत देख ली है।", "The department has seen your complaint."),
    "in_progress": ("आपकी शिकायत पर काम चल रहा है।", "Work on your complaint is in progress."),
    "escalated": ("आपकी शिकायत वरिष्ठ अधिकारी को भेजी गई है।", "Your complaint has been escalated to a senior officer."),
    "resolved": ("विभाग ने बताया है कि आपकी शिकायत हल कर दी गई है।", "The department says your complaint has been resolved."),
    "rejected": ("आपकी शिकायत विभाग ने अस्वीकार कर दी है।", "The department has rejected your complaint."),
    "closed": ("आपकी शिकायत बंद हो चुकी है।", "Your complaint is closed."),
}


def ticket_suffix(ticket_id: str) -> str:
    alnum = re.sub(r"[^A-Z0-9]", "", ticket_id.upper())
    return alnum[-6:] if ticket_id.startswith("SS-") else alnum[-4:]


def ticket_id_spoken(ticket_id: str) -> str:
    """Spaced for TTS, character by character: "7 K 3 Q X 2"."""
    return " ".join(ticket_suffix(ticket_id))


def _hour_hi(h: int) -> str:
    part = "सुबह" if 4 <= h < 12 else "दोपहर" if 12 <= h < 16 else "शाम" if 16 <= h < 20 else "रात"
    return f"{part} {h % 12 or 12} बजे"


def due_spoken(due: datetime | None, now: datetime | None = None) -> tuple[str | None, str | None]:
    if due is None:
        return None, None
    local = as_utc(due).astimezone(IST)
    today = (now or utcnow()).astimezone(IST).date()
    if local.date() == today:
        day_hi, day_en = "आज", "today"
    elif local.date() == today + timedelta(days=1):
        day_hi, day_en = "कल", "tomorrow"
    else:
        day_hi = f"{local.day} {HI_MONTHS[local.month - 1]}"
        day_en = f"{local.day} {local:%b}"
    hour_en = f"{local.hour % 12 or 12} {'AM' if local.hour < 12 else 'PM'}"
    return f"{day_hi} {_hour_hi(local.hour)} तक", f"by {hour_en} {day_en}"


def status_spoken(status: str) -> tuple[str, str]:
    return STATUS_SPOKEN.get(status, STATUS_SPOKEN["new"])
