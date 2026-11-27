from datetime import UTC, datetime

import pytest

from app.ai import parsers as P
from app.domain import IST

# Thursday 27 Nov 2025, 17:30 IST
NOW = datetime(2025, 11, 27, 12, 0, tzinfo=UTC)


def when(text, **kw):
    r = P.parse_when(text, NOW, **kw)
    return None if r is None else (datetime.fromisoformat(r["iso"]).astimezone(IST), r["precision"])


@pytest.mark.parametrize(
    "text,expected",
    [
        ("15000", 15000), ("₹15,000", 15000), ("Rs. 15000", 15000), ("15 hazaar", 15000), ("15k", 15000),
        ("1.5 lakh", 150000), ("1,50,000 rupaye", 150000), ("18,500 rupaye kat gaye", 18500),
        ("१५००० रुपये", 15000), ("15 हज़ार", 15000), ("15000 tha", 15000),
        ("koi paisa nahi gaya", 0), ("no money lost", 0), ("0", 0),
    ],
)
def test_parse_amount(text, expected):
    assert P.parse_amount(text) == expected


@pytest.mark.parametrize("text", ["bahut saare", "pata nahi kitne", "a lot"])
def test_parse_amount_invalid(text):
    assert P.parse_amount(text) is None


def test_parse_amount_strict_needs_marker():
    assert P.parse_amount("3 ghante pehle 2 baar call aaya", strict=True) is None
    assert P.parse_amount("account se 9,999 rupaye nikal gaye", strict=True) == 9999


def test_format_inr():
    assert P.format_inr(150000) == "₹1,50,000"
    assert P.format_inr(15000) == "₹15,000"
    assert P.format_inr(999) == "₹999"


@pytest.mark.parametrize(
    "text,expected",
    [
        ("ek mahine se", "1 month"), ("Meri gali ki light ek mahine se band hai", "1 month"),
        ("2 din se", "2 days"), ("for the past two weeks", "2 weeks"), ("since 3 days", "3 days"),
        ("kal se", "1 day"), ("दो दिन से", "2 days"), ("पिछले महीने से", "1 month"), ("aaj se", "today"),
    ],
)
def test_parse_duration(text, expected):
    assert P.parse_duration(text) == expected


def test_parse_duration_strict_requires_context():
    assert P.parse_duration("3 hours of power cut", strict=True) is None
    assert P.parse_duration("3 days", strict=False) == "3 days"


@pytest.mark.parametrize(
    "text,expected_ist,precision",
    [
        ("2 ghante pehle", datetime(2025, 11, 27, 15, 30), "datetime"),
        ("30 minutes ago", datetime(2025, 11, 27, 17, 0), "datetime"),
        ("abhi abhi", datetime(2025, 11, 27, 17, 30), "datetime"),
        ("kal raat 9 baje hua", datetime(2025, 11, 26, 21, 0), "datetime"),
        ("kal raat 9 baje paise kat gaye", datetime(2025, 11, 26, 21, 0), "datetime"),
        ("yesterday 9 pm", datetime(2025, 11, 26, 21, 0), "datetime"),
        ("कल रात 9 बजे हुआ", datetime(2025, 11, 26, 21, 0), "datetime"),
        ("aaj subah 10 baje", datetime(2025, 11, 27, 10, 0), "datetime"),
        ("aaj dopahar 2 baje", datetime(2025, 11, 27, 14, 0), "datetime"),
        ("kal raat ko hua", datetime(2025, 11, 26, 21, 0), "datetime"),
        ("kal subah 10 baje hoga", datetime(2025, 11, 28, 10, 0), "datetime"),
        ("tomorrow 9 am", datetime(2025, 11, 28, 9, 0), "datetime"),
        ("3 din pehle", datetime(2025, 11, 24, 12, 0), "date"),
        ("parso hua tha", datetime(2025, 11, 25, 12, 0), "date"),
        ("day before yesterday", datetime(2025, 11, 25, 12, 0), "date"),
        ("25/11/2025", datetime(2025, 11, 25, 12, 0), "date"),
        ("25-11-25", datetime(2025, 11, 25, 12, 0), "date"),
        ("10 November", datetime(2025, 11, 10, 12, 0), "date"),
        ("November 10, 2024", datetime(2024, 11, 10, 12, 0), "date"),
        ("15 dec", datetime(2024, 12, 15, 12, 0), "date"),  # no year + future -> last year
        ("2025-11-20", datetime(2025, 11, 20, 12, 0), "date"),
    ],
)
def test_parse_when(text, expected_ist, precision):
    dt, prec = when(text)
    assert dt.replace(tzinfo=None) == expected_ist
    assert prec == precision


def test_parse_when_today_without_time_is_clamped_to_now():
    dt, prec = when("aaj")
    assert prec == "date"
    assert dt <= NOW.astimezone(IST)


@pytest.mark.parametrize("text", ["pata nahi", "kabhi", "31/02/2025", "something"])
def test_parse_when_invalid(text):
    assert P.parse_when(text, NOW) is None


def test_parse_when_future_is_returned_for_validation():
    dt, _ = when("25/12/2099")
    assert dt.year == 2099  # rejected later by fields.validate


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Meri gali Vijay Nagar, Indore mein hai", "Vijay Nagar, Indore"),
        ("near Kothrud, Pune", "Kothrud, Pune"),
        ("Ward 37, Vijay Nagar, Indore", "Ward 37, Vijay Nagar, Indore"),
        ("lost money in Pune", "Pune"),
        ("गोमती नगर लखनऊ", "लखनऊ"),  # Devanagari has no capitals, so only the city is taken
        ("near the bus stand", None),  # no known city: not guessed
    ],
)
def test_extract_location(text, expected):
    assert P.extract_location(text) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Vijay Nagar, Indore.", "Vijay Nagar, Indore"),
        ("I live in Vijay Nagar, Indore", "Vijay Nagar, Indore"),
        ("Main Vijay Nagar mein rehti hoon", "Vijay Nagar"),
        ("Bhopal hai", "Bhopal"),
        ("कंकड़बाग, पटना", "कंकड़बाग, पटना"),
        ("12", None),
        (".", None),
    ],
)
def test_clean_location(text, expected):
    assert P.clean_location(text) == expected


def test_reference_and_account_numbers():
    assert P.parse_reference("UTR 432198765432") == "432198765432"
    assert P.parse_reference("ref is AXIS12345678") == "AXIS12345678"
    assert P.parse_reference("123456") is None  # too short; could be an OTP
    assert P.parse_reference("my upi ref no 512345678901 hai", strict=True) == "512345678901"
    assert P.parse_account_number("consumer number is 1234567890", strict=True) == "1234567890"
    assert P.parse_account_number("bill galat hai", strict=True) is None


def test_month_period():
    assert P.parse_month_period("November ka bill") == "November"
    assert P.parse_month_period("is mahine ka") == "This month"
    assert P.parse_month_period("pichle mahine") == "Last month"
    assert P.parse_month_period("नवंबर") == "November"
