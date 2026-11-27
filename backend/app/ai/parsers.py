"""Deterministic parsers for English, Hinglish and Hindi (Devanagari) answers.

Each parser returns None when it cannot interpret the text with confidence.
`strict=True` is used when scanning free text for opportunistic extraction; it requires
explicit markers (currency words, "ago", "since") so nothing is guessed.
"""

import re
from datetime import datetime, timedelta
from datetime import time as dtime

from app.domain import IST

# Word boundaries that also work for Devanagari (where \b fails on vowel signs).
SEP = r"\s,.;:!?।()\"'/\-"
L = rf"(?<![^{SEP}])"
R = rf"(?![^{SEP}])"

# A bare word-tail pattern stops at Devanagari vowel signs (the "ा" in "भरा"), so Hindi stems never matched.
WORD_TAIL = r"[\w\u0900-\u097F]*"


def tails(pattern: str) -> str:
    r"""Make every `\w*` in a pattern also accept Devanagari vowel signs."""
    return pattern.replace(r"\w*", WORD_TAIL)


_DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def normalize(text: str) -> str:
    t = text.translate(_DEV_DIGITS).replace("’", "'").replace("‘", "'")
    t = re.sub(r"(?<=\d),(?=\d)", "", t)  # 18,500 -> 18500 ; 1,50,000 -> 150000
    return re.sub(r"\s+", " ", t).strip()


def low(text: str) -> str:
    return normalize(text).lower()


NUMBER_WORDS: dict[str, float] = {
    "a": 1, "an": 1, "one": 1, "ek": 1, "एक": 1,
    "two": 2, "do": 2, "दो": 2,
    "three": 3, "teen": 3, "तीन": 3,
    "four": 4, "char": 4, "chaar": 4, "चार": 4,
    "five": 5, "paanch": 5, "panch": 5, "पांच": 5, "पाँच": 5,
    "six": 6, "chhe": 6, "chhah": 6, "छह": 6, "छः": 6,
    "seven": 7, "saat": 7, "सात": 7,
    "eight": 8, "aath": 8, "आठ": 8,
    "nine": 9, "nau": 9, "नौ": 9,
    "ten": 10, "das": 10, "दस": 10,
    "fifteen": 15, "pandrah": 15, "पंद्रह": 15,
    "twenty": 20, "bees": 20, "बीस": 20,
    "dedh": 1.5, "डेढ़": 1.5, "dhai": 2.5, "ढाई": 2.5,
}
_NUM_ALT = "|".join(sorted(map(re.escape, NUMBER_WORDS), key=len, reverse=True))
NUM = rf"(\d+(?:\.\d+)?|{_NUM_ALT})"


def to_number(token: str) -> float:
    token = token.lower()
    return NUMBER_WORDS[token] if token in NUMBER_WORDS else float(token)


# ---------------------------------------------------------------------------- duration

DURATION_UNITS: dict[str, tuple[str, ...]] = {
    "hour": ("hours", "hour", "hrs", "hr", "ghanton", "ghante", "ghanta", "घंटों", "घंटे", "घंटा"),
    "day": ("days", "day", "dinon", "dino", "din", "दिनों", "दिन"),
    "week": ("weeks", "week", "haftey", "hafte", "hafta", "हफ़्ते", "हफ्ते", "हफ्ता", "सप्ताह"),
    "month": ("months", "month", "mahinon", "maheene", "mahine", "mahina", "महीनों", "महीने", "महीना"),
    "year": ("years", "year", "saal", "sal", "साल", "वर्ष"),
}
_UNIT_TO_CANON = {w: unit for unit, words in DURATION_UNITS.items() for w in words}
_UNIT_ALT = "|".join(sorted(map(re.escape, _UNIT_TO_CANON), key=len, reverse=True))
_DUR = rf"{L}{NUM}\s*({_UNIT_ALT}){R}"
_DUR_CONTEXT_BEFORE = rf"{L}(?:for|since|past|last|from|pichle|pichhle|पिछले)\s+(?:the\s+)?(?:past\s+|last\s+)?"
_DUR_CONTEXT_AFTER = rf"\s*(?:se|से|from|now|ho\s+gaye|ho\s+gaya|ho\s+gayi|hone|से\s+है){R}"


def _canon_duration(n: float, unit: str) -> str:
    n_str = f"{n:g}"
    return f"{n_str} {unit}" + ("" if n == 1 else "s")


def parse_duration(text: str, *, strict: bool = False) -> str | None:
    t = low(text)
    for pat in (_DUR_CONTEXT_BEFORE + _DUR, _DUR + _DUR_CONTEXT_AFTER):
        m = re.search(pat, t)
        if m:
            return _canon_duration(to_number(m.group(1)), _UNIT_TO_CANON[m.group(2)])
    if re.search(rf"{L}(?:kal\s+se|since\s+yesterday|कल\s+से){R}", t):
        return "1 day"
    if re.search(rf"{L}(?:parso\s+se|parson\s+se|परसों\s+से){R}", t):
        return "2 days"
    if re.search(rf"{L}(?:pichle|pichhle|last|पिछले)\s+(?:hafte|week|हफ्ते)(?:\s+se|\s+से)?{R}", t):
        return "1 week"
    if re.search(rf"{L}(?:pichle|pichhle|last|पिछले)\s+(?:mahine|month|महीने)(?:\s+se|\s+से)?{R}", t):
        return "1 month"
    if re.search(rf"{L}(?:aaj\s+se|since\s+today|from\s+today|आज\s+से){R}", t):
        return "today"
    if strict:
        return None
    m = re.search(_DUR, t)
    if m:
        return _canon_duration(to_number(m.group(1)), _UNIT_TO_CANON[m.group(2)])
    return None


# ---------------------------------------------------------------------------- amount

_MULT = {
    "k": 1_000, "thousand": 1_000, "hazaar": 1_000, "hazar": 1_000, "hajar": 1_000, "hazzar": 1_000,
    "हज़ार": 1_000, "हजार": 1_000,
    "lakh": 100_000, "lakhs": 100_000, "lac": 100_000, "लाख": 100_000,
    "crore": 10_000_000, "cr": 10_000_000, "करोड़": 10_000_000, "करोड": 10_000_000,
}
_MULT_ALT = "|".join(sorted(map(re.escape, _MULT), key=len, reverse=True))
_CURRENCY = r"(?:₹|rs\.?|inr|rupaye|rupaiye|rupay|rupees|rupee|rupiya|rupiye|रुपये|रुपए|रुपया|रु\.?)"
_AMOUNT_RE = re.compile(
    rf"(?P<pre>{_CURRENCY}\s*)?(?<![\d.])(?P<num>\d+(?:\.\d+)?)\s*(?P<mult>{_MULT_ALT})?{R}\s*(?P<post>{_CURRENCY})?",
    re.IGNORECASE,
)
_NO_LOSS_RE = re.compile(
    rf"{L}(?:no\s+money|nothing|zero|koi\s+paisa\s+nahi|koi\s+paise\s+nahi|paise\s+nahi\s+gaye|paisa\s+nahi\s+gaya"
    rf"|kuch\s+nahi\s+gaya|kuch\s+nahi|कोई\s+पैसा\s+नहीं|पैसे\s+नहीं\s+गए|कुछ\s+नहीं)",
    re.IGNORECASE,
)


def parse_amount(text: str, *, strict: bool = False) -> int | None:
    t = low(text)
    best: int | None = None
    for m in _AMOUNT_RE.finditer(t):
        value = float(m.group("num")) * (_MULT.get(m.group("mult") or "", 1))
        marked = bool(m.group("pre") or m.group("post") or m.group("mult"))
        if marked:
            return int(round(value))
        if best is None and not strict:
            best = int(round(value))
    if best is not None:
        return best
    if not strict and _NO_LOSS_RE.search(t):
        return 0
    return None


def format_inr(amount: int) -> str:
    """Indian digit grouping: 150000 -> ₹1,50,000."""
    s = str(int(amount))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
        s = f"{head},{tail}"
    return f"₹{s}"


# ---------------------------------------------------------------------------- date / time

MONTHS: dict[str, int] = {
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3, "april": 4, "apr": 4,
    "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7, "august": 8, "aug": 8,
    "september": 9, "sept": 9, "sep": 9, "october": 10, "oct": 10, "november": 11, "nov": 11,
    "december": 12, "dec": 12,
    "जनवरी": 1, "फरवरी": 2, "फ़रवरी": 2, "मार्च": 3, "अप्रैल": 4, "मई": 5, "जून": 6, "जुलाई": 7,
    "अगस्त": 8, "सितंबर": 9, "सितम्बर": 9, "अक्टूबर": 10, "नवंबर": 11, "नवम्बर": 11,
    "दिसंबर": 12, "दिसम्बर": 12,
}
_MONTH_ALT = "|".join(sorted(map(re.escape, MONTHS), key=len, reverse=True))
_AGO = r"(?:pehle|pahle|phle|pehele|ago|before|पहले)"

_PERIODS = {
    "morning": (r"subah|morning|सुबह", 9),
    "afternoon": (r"dopahar|dopehar|afternoon|दोपहर", 14),
    "evening": (r"shaam|sham|evening|शाम", 18),
    "night": (r"raat|night|tonight|रात", 21),
}


def _ist_midday(d: datetime, now: datetime) -> datetime:
    """Date-only answers are stored at 12:00 IST; "today" is clamped so it is never in the future."""
    dt = d.replace(hour=12, minute=0, second=0, microsecond=0)
    return min(dt, now) if dt.date() == now.date() else dt


_KAL = rf"{L}(?:kal|kl|कल){R}"
_PARSO = rf"{L}(?:parso|parson|परसों){R}"
_PAST_WORDS = re.compile(
    rf"{L}(?:hua|hui|hue|tha|thi|gaya|gayi|gaye|gai|kiya|kiye|liya|diya|aaya|aayi|aaye|aya|aye|nikle|nikla|nikal\s+gaye"
    rf"|bheja|bheji|maanga|manga|kate|pehle|ago|हुआ|हुई|हुए|था|थी|थे|गया|गई|गए|किया|लिया|दिया|आया|आई|कटे|निकले"
    rf"|भेजा|मांगा|पहले){R}",
    re.IGNORECASE,
)
_FUTURE_WORDS = re.compile(
    rf"{L}(?:hoga|hogi|honge|karunga|karungi|karenge|jayega|jaayega|aayega|ayega|milega|aane\s+wala|agle|agla"
    rf"|होगा|होगी|होंगे|करूँगा|करूंगा|करेंगे|जाएगा|आएगा|मिलेगा|आने\s+वाला|अगले){R}",
    re.IGNORECASE,
)
AMBIGUOUS_KEY = "ambiguous"


def day_direction(text: str) -> str | None:
    """'past' / 'future' if the sentence's own tense settles what "kal" or "parso" means."""
    t = low(text)
    past, future = bool(_PAST_WORDS.search(t)), bool(_FUTURE_WORDS.search(t))
    if past == future:
        return None
    return "past" if past else "future"


def parse_when(text: str, now: datetime, *, strict: bool = False, day_hint: str | None = None) -> dict | None:
    """Parse a moment. Returns {"iso", "precision"} in UTC, None, or {"ambiguous": "kal"|"parso"}.

    "kal" means both yesterday and tomorrow (and "parso" both the day before yesterday and the day after
    tomorrow). The tense of the sentence or `day_hint` ("past"/"future") decides; otherwise the result is
    ambiguous and the caller must ask.
    """
    t = low(text)
    now_ist = now.astimezone(IST)
    today = now_ist.replace(hour=0, minute=0, second=0, microsecond=0)

    def out(dt: datetime, precision: str) -> dict:
        return {"iso": dt.astimezone(IST).astimezone(now.tzinfo).isoformat(), "precision": precision}

    # Relative: "2 ghante pehle", "30 minutes ago", "3 din pehle"
    rel = [
        (r"(?:minutes?|mins?|minat|मिनट)", lambda n: (now_ist - timedelta(minutes=n), "datetime")),
        (r"(?:hours?|hrs?|ghante|ghanta|घंटे|घंटा)", lambda n: (now_ist - timedelta(hours=n), "datetime")),
        (r"(?:days?|din|दिन)", lambda n: (_ist_midday(today - timedelta(days=n), now_ist), "date")),
        (r"(?:weeks?|hafte|hafta|हफ्ते|हफ़्ते)", lambda n: (_ist_midday(today - timedelta(weeks=n), now_ist), "date")),
        (r"(?:months?|mahine|mahina|महीने)", lambda n: (_ist_midday(today - timedelta(days=30 * n), now_ist), "date")),
    ]
    for unit, fn in rel:
        m = re.search(rf"{L}{NUM}\s*{unit}\s*{_AGO}{R}", t)
        if m:
            dt, prec = fn(to_number(m.group(1)))
            return out(dt, prec)

    if re.search(rf"{L}(?:abhi\s+abhi|just\s+now|right\s+now|abhi|अभी\s+अभी|अभी){R}", t):
        return out(now_ist, "datetime")

    base: datetime | None = None
    explicit_year = True

    if m := re.search(r"(?<!\d)(\d{4})-(\d{1,2})-(\d{1,2})(?!\d)", t):
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        base = _safe_date(y, mo, d)
    elif m := re.search(r"(?<!\d)(\d{1,2})[/\-](\d{1,2})(?:[/\-](\d{2,4}))?(?!\d)", t):
        d, mo = int(m.group(1)), int(m.group(2))
        y = m.group(3)
        explicit_year = y is not None
        year = (int(y) + 2000 if len(y) == 2 else int(y)) if y else now_ist.year
        base = _safe_date(year, mo, d)
    elif m := re.search(rf"(?<!\d)(\d{{1,2}})(?:st|nd|rd|th)?\s*(?:of\s+)?({_MONTH_ALT})\w*(?:\s*,?\s*(\d{{4}}))?", t):
        explicit_year = m.group(3) is not None
        base = _safe_date(int(m.group(3) or now_ist.year), MONTHS[m.group(2)], int(m.group(1)))
    elif m := re.search(rf"{L}({_MONTH_ALT})\w*\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:\s*,?\s*(\d{{4}}))?(?!\d)", t):
        explicit_year = m.group(3) is not None
        base = _safe_date(int(m.group(3) or now_ist.year), MONTHS[m.group(1)], int(m.group(2)))

    if base is not None:
        base = base.replace(tzinfo=IST)
        if not explicit_year and base > today:
            base = base.replace(year=base.year - 1)
    else:
        direction = day_hint or day_direction(t)
        sign = {"past": -1, "future": 1}.get(direction or "")
        if re.search(rf"{L}day\s+before\s+yesterday{R}", t):
            base = today - timedelta(days=2)
        elif re.search(rf"{L}day\s+after\s+tomorrow{R}", t):
            base = today + timedelta(days=2)
        elif re.search(rf"{L}(?:yesterday|last\s+night){R}", t):
            base = today - timedelta(days=1)
        elif re.search(rf"{L}tomorrow{R}", t):
            base = today + timedelta(days=1)
        elif re.search(_PARSO, t):
            if sign is None:
                return {AMBIGUOUS_KEY: "parso"}
            base = today + timedelta(days=2 * sign)
        elif re.search(_KAL, t):
            if sign is None:
                return {AMBIGUOUS_KEY: "kal"}
            base = today + timedelta(days=sign)
        elif re.search(rf"{L}(?:aaj|aj|today|tonight|this\s+morning|this\s+evening|आज){R}", t):
            base = today

    hour = minute = None
    if m := re.search(r"(?<!\d)(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm|a\.m\.?|p\.m\.?|baje|bje|बजे|o'?clock)", t):
        hour, minute = int(m.group(1)), int(m.group(2) or 0)
        suffix = m.group(3)
        if suffix.startswith("p") and hour < 12:
            hour += 12
        elif suffix.startswith("a") and hour == 12:
            hour = 0
    period = next((name for name, (pat, _) in _PERIODS.items() if re.search(rf"{L}(?:{pat}){R}", t)), None)
    if hour is not None and period:
        if period == "afternoon" and 1 <= hour <= 5:
            hour += 12
        elif period == "evening" and 1 <= hour <= 11:
            hour += 12
        elif period == "night":
            if 6 <= hour <= 11:
                hour += 12
            elif hour == 12:
                hour = 0
    elif hour is None and period and base is not None:
        hour, minute = _PERIODS[period][1], 0

    if base is None and hour is None:
        return None
    if base is None:
        if strict:
            return None
        base = today
    if hour is not None:
        if not (0 <= hour <= 23 and 0 <= (minute or 0) <= 59):
            return None
        return out(datetime.combine(base.date(), dtime(hour, minute or 0), tzinfo=IST), "datetime")
    return out(_ist_midday(base, now_ist), "date")


def _safe_date(y: int, mo: int, d: int) -> datetime | None:
    try:
        return datetime(y, mo, d)
    except ValueError:
        return None


def parse_month_period(text: str) -> str | None:
    t = low(text)
    if m := re.search(rf"{L}({_MONTH_ALT})\w*(?:\s+(\d{{4}}))?", t):
        name = next(k for k, v in MONTHS.items() if v == MONTHS[m.group(1)] and k.isascii() and len(k) > 3)
        return name.capitalize() + (f" {m.group(2)}" if m.group(2) else "")
    if re.search(rf"{L}(?:is\s+mahine|this\s+month|current\s+month|इस\s+महीने){R}", t):
        return "This month"
    if re.search(rf"{L}(?:pichle\s+mahine|pichhle\s+mahine|last\s+month|previous\s+month|पिछले\s+महीने){R}", t):
        return "Last month"
    return None


# ---------------------------------------------------------------------------- location

KNOWN_CITIES = (
    "Agra", "Ahmedabad", "Ajmer", "Aligarh", "Allahabad", "Amritsar", "Aurangabad", "Bareilly",
    "Bengaluru", "Bangalore", "Bhopal", "Bhubaneswar", "Bikaner", "Chandigarh", "Chennai", "Coimbatore",
    "Cuttack", "Dehradun", "Delhi", "New Delhi", "Dhanbad", "Durg", "Faridabad", "Gaya", "Ghaziabad",
    "Gorakhpur", "Gurugram", "Gurgaon", "Guwahati", "Gwalior", "Howrah", "Hubli", "Hyderabad", "Indore",
    "Jabalpur", "Jaipur", "Jalandhar", "Jammu", "Jamshedpur", "Jhansi", "Jodhpur", "Kanpur", "Kochi",
    "Kolkata", "Kota", "Kozhikode", "Lucknow", "Ludhiana", "Madurai", "Mangaluru", "Meerut", "Moradabad",
    "Mumbai", "Mysuru", "Mysore", "Nagpur", "Nashik", "Navi Mumbai", "Noida", "Patna", "Prayagraj",
    "Pune", "Raipur", "Rajkot", "Ranchi", "Srinagar", "Surat", "Thane", "Thiruvananthapuram",
    "Tiruchirappalli", "Udaipur", "Ujjain", "Vadodara", "Varanasi", "Vijayawada", "Visakhapatnam",
    "इंदौर", "भोपाल", "दिल्ली", "मुंबई", "पटना", "लखनऊ", "जयपुर", "पुणे", "कानपुर", "वाराणसी",
    "आगरा", "नागपुर", "रांची", "रायपुर", "ग्वालियर", "जबलपुर", "उज्जैन", "कोलकाता", "चेन्नई",
    "हैदराबाद", "अहमदाबाद", "सूरत", "नोएडा", "गाज़ियाबाद", "गुड़गांव", "चंडीगढ़",
)
# Also common Hinglish words ("paani bhar gaya" = "water collected"), so these must be capitalised.
AMBIGUOUS_CITIES = {"Gaya", "Durg", "Kota"}
_CITY_ALT = "|".join(sorted(map(re.escape, KNOWN_CITIES), key=len, reverse=True))
_CITY_RE = re.compile(rf"{L}({_CITY_ALT}){R}", re.IGNORECASE)


def _city_matches(text: str):
    for m in _CITY_RE.finditer(text):
        canon = next((c for c in KNOWN_CITIES if c.lower() == m.group(1).lower()), m.group(1))
        if canon in AMBIGUOUS_CITIES and m.group(1) != canon:
            continue
        yield m, canon
_LOC_STOP = {
    "meri", "mera", "mere", "my", "the", "in", "at", "near", "i", "we", "hamari", "hamara", "humari",
    "main", "mai", "yeh", "this", "our", "it", "is", "from", "and", "aur", "ki", "ka", "ke",
}
_WARD_RE = re.compile(r"(?i)\bward\s*(?:no\.?|number|#)?\s*[-:]?\s*(\d+[a-z]?)\b|वार्ड\s*(?:नंबर|नं\.?)?\s*(\d+)")


def find_city(text: str) -> str | None:
    found = next(_city_matches(normalize(text)), None)
    return found[1] if found else None


def extract_location(text: str) -> str | None:
    """Find "<Area>, <Known City>" in free text. Requires a known city to avoid guessing."""
    t = normalize(text)
    found = next(_city_matches(t), None)
    if not found:
        return None
    m, city = found
    before = t[: m.start()].rstrip(" ,")
    area_words: list[str] = []
    for w in reversed(before.split()):
        w_clean = w.strip(",.")
        starts_ok = bool(w_clean) and (w_clean[0].isupper() or w_clean[0].isdigit())
        if not starts_ok or w_clean.lower() in _LOC_STOP or len(area_words) >= 3:
            break
        area_words.insert(0, w_clean)
    # Drop leading digit-only tokens (e.g. an amount right before the area name).
    while area_words and area_words[0].isdigit():
        area_words.pop(0)
    parts = []
    if ward := _WARD_RE.search(t):
        parts.append(f"Ward {ward.group(1) or ward.group(2)}")
    if area_words:
        parts.append(" ".join(area_words))
    parts.append(city)
    return ", ".join(dict.fromkeys(parts))


_LOC_PREFIX = re.compile(
    r"^(?:(?:main|mai|hum|ham)\s+(?=\S+(?:\s+\S+)*\s+(?:mein|me|mai)\s+(?:rehta|rehti|rehte|rahta|rahti|rahte))"
    r"|(?:main|mai|hum|ham|i|we)\s+(?:live|stay|rehta|rehti|rehte|rahta|rahti|rahte)\s+(?:in|at|hoon|hun|hu|hain)?\s*"
    r"|(?:i\s*am|i'm|we\s*are)\s+(?:in|at|from)\s+|(?:it\s+is|it's|its|this\s+is)\s+(?:in|at|near)\s+"
    r"|(?:location|area|address|jagah|pata|my\s+area|mera\s+area|meri\s+location)\s*(?:is|hai|:)?\s+"
    r"|(?:in|at|near)\s+|मैं\s+|हम\s+)",
    re.IGNORECASE,
)
_LOC_SUFFIX = re.compile(
    r"(?:\s+(?:mein|me|mai|par|pe|में|पर))?\s*(?:(?:rehta|rehti|rehte|rahta|rahti|rahte|रहता|रहती|रहते)\s*"
    r"(?:hoon|hun|hu|hain|hai|हूँ|हूं|हैं)?|hai|h|hain|है|हैं)?\s*$",
    re.IGNORECASE,
)


def clean_location(text: str) -> str | None:
    t = normalize(text).strip(" .,!?।")
    prev = None
    while prev != t:
        prev = t
        t = _LOC_PREFIX.sub("", t).strip(" .,!?।")
        t = _LOC_SUFFIX.sub("", t).strip(" .,!?।")
    if len(t) < 2 or not re.search(r"[^\W\d_]", t):
        return None
    return t[:200]


# ---------------------------------------------------------------------------- identifiers

_REF_MARKER = r"(?:utr|ref(?:erence)?|rrn|transaction\s*(?:id|no\.?|number)?|txn\s*(?:id|no\.?)?)"


def parse_reference(text: str, *, strict: bool = False) -> str | None:
    t = normalize(text)
    if strict:
        m = re.search(rf"(?i){_REF_MARKER}\s*(?:is|hai|:|#|-)?\s*([A-Za-z0-9]{{8,30}})", t)
        if m and re.search(r"\d", m.group(1)):
            return m.group(1).upper()
        m = re.search(r"(?<!\d)(\d{12})(?!\d)", t)  # UPI RRN is 12 digits
        return m.group(1) if m else None
    for tok in re.findall(r"[A-Za-z0-9]{8,30}", t):
        if re.search(r"\d", tok) and len(re.sub(r"\D", "", tok)) >= 4:
            return tok.upper()
    return None


def parse_account_number(text: str, *, strict: bool = False) -> str | None:
    t = normalize(text)
    if strict:
        m = re.search(
            r"(?i)(?:consumer|account|ca|k|connection|service|ivrs)\s*(?:no\.?|number|num|#)\s*(?:is|hai|:)?\s*([A-Za-z0-9\-]{5,20})",
            t,
        )
        return m.group(1).upper() if m and len(re.sub(r"\D", "", m.group(1))) >= 4 else None
    for tok in re.findall(r"[A-Za-z0-9\-]{5,20}", t):
        if len(re.sub(r"\D", "", tok)) >= 4:
            return tok.upper()
    return None


# ---------------------------------------------------------------------------- generic text

_TEXT_PREFIX = re.compile(
    r"^(?:it\s+(?:is|was)|it's|its|that\s+is|this\s+is|the\s+\w+\s+is|woh|wo|yeh|ye|mera|meri|mere|my)\s+",
    re.IGNORECASE,
)
_TEXT_SUFFIX = re.compile(
    r"\s+(?:se\s+(?:liya|li|kharida|kharidi|mangaya|mangwaya|order\s+kiya)(?:\s+(?:tha|thi|hai))?"
    r"|ka|ki|ke|hai|tha|thi|h|है|था|थी|से\s+लिया(?:\s+था)?)$",
    re.IGNORECASE,
)


def clean_text(text: str, *, max_len: int = 200) -> str | None:
    t = normalize(text).strip(" .,!?।")
    prev = None
    while prev != t:
        prev = t
        t = _TEXT_PREFIX.sub("", t).strip(" .,!?।")
        t = _TEXT_SUFFIX.sub("", t).strip(" .,!?।")
    if len(t) < 2 or not re.search(r"[^\W_]", t):
        return None
    return t[:max_len]
