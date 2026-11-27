"""Rule-based provider for English, Hindi and Hinglish. No network, no API key, fully deterministic."""

import re
from datetime import datetime
from typing import Any

from app.ai import parsers as P
from app.ai.base import AIProvider, Classification, CorrectionRequest, Intent, Parsed
from app.domain import Category, Language


def _rx(alternation: str) -> re.Pattern[str]:
    return re.compile(rf"{P.L}(?:{P.tails(alternation)}){P.R}", re.IGNORECASE)


# ---------------------------------------------------------------------------- category lexicon
# (pattern, weight). Weight 2 = strong signal on its own; weight 1 = supporting signal only.

CATEGORY_LEXICON: dict[Category, list[tuple[re.Pattern[str], int]]] = {
    Category.MUNICIPAL: [
        (_rx(r"street\s*lights?|road\s*lights?|(?:gali|sadak|mohall?e|colony)\s+(?:ki|ka|ke|mein|me)\s+(?:light|lights|batti|bulb)"
             r"|khambe\s+(?:ki|ka)\s+(?:light|batti)|स्ट्रीट\s*लाइट|गली\s+की\s+(?:लाइट|बत्ती)"), 2),
        (_rx(r"garbage|kooda|kuda|kachra|kachara|trash|safai|sweeper|कूड़ा|कूडा|कचरा|सफाई"), 2),
        (_rx(r"pot\s*holes?|gaddh?a|gaddhe|gadde|road\s+(?:is\s+)?(?:damaged|broken)|sadak\s+(?:toot|tut)\w*|सड़क|गड्ढा|गड्ढे"), 2),
        (_rx(r"naal[ia]|nali|nala|drains?|drainage|sewer\w*|sewage|gutter|manholes?|नाली|नाला|सीवर|गटर|मैनहोल"), 2),
        (_rx(r"paani\s+bhar\w*|pani\s+bhar\w*|water\s*logg\w*|flooded|jal\s*bharav|पानी\s+भर\w*|जलभराव"), 2),
        (_rx(r"water\s+supply|(?:paani|pani)\s+(?:nahi|nahin|nhi)\s+(?:aa|aata|aati|aa\s+raha)\w*|ganda\s+(?:paani|pani)"
             r"|dirty\s+water|nal\s+(?:mein|me|se)|पानी\s+नहीं|गंदा\s+पानी|नल\s+से"), 2),
        (_rx(r"municipal\w*|nagar\s+nigam|nagar\s+palika|corporation|नगर\s+निगम|नगर\s+पालिका"), 2),
        (_rx(r"stray\s+(?:dogs?|cattle|animals?)|awara\s+(?:kutte|janwar|pashu)|आवारा"), 2),
        (_rx(r"gali|mohall?a|mohalle|colony|sadak|road|street|गली|मोहल्ले|मोहल्ला"), 1),
        (_rx(r"paani|pani|water|पानी"), 1),
    ],
    Category.ELECTRICITY: [
        (_rx(r"bijli|bijlee|electricity|electric\s+supply|power\s*cuts?|power\s+supply|power\s+outage|no\s+power|outage"
             r"|load\s*shedding|transformer|voltage|discom|meter|बिजली|मीटर|ट्रांसफार्मर|ट्रांसफॉर्मर|वोल्टेज"), 2),
        (_rx(r"light\s+(?:nahi|nahin|nhi|chali|gayi|gai|gyi|kat\w*)|lights?\s+(?:is\s+|are\s+)?(?:gone|cut|out)"
             r"|लाइट\s+(?:नहीं|चली|गई|कट)"), 2),
        (_rx(r"(?:live|exposed|naked|hanging|loose)\s+(?:electric(?:al)?\s+)?wires?|electrocut\w*"
             r"|(?:nanga|khula|toota|latakta|latka)\s+(?:hua\s+)?(?:bijli\s+ka\s+)?taar|bijli\s+(?:ka|ke)\s+taar"
             r"|current\s+(?:lag|maar|aa)\w*|करंट|(?:नंगा|खुला|टूटा|लटकता)\s*(?:हुआ\s*)?तार"), 2),
        (_rx(r"bill|billing|बिल|light|current|wires?|taar|तार|connection|कनेक्शन"), 1),
    ],
    Category.CYBER_FRAUD: [
        (_rx(r"fraud\w*|scam\w*|cyber|hack\w*|phishing|thag\w*|dhokhadhadi|धोखाधड़ी|ठगी|ठग|फ्रॉड|फ्राड|स्कैम|साइबर"), 2),
        (_rx(r"upi|otp|kyc|यूपीआई|ओटीपी|केवाईसी"), 2),
        (_rx(r"(?:paise|paisa|rupaye|rupees|money|amount)\s+(?:kat|cut|nikal|chale|debit)\w*"
             r"|(?:account|khate|khaate|bank)\s+se\s+(?:\S+\s+)?(?:paise|paisa|rupaye|rupees)"
             r"|unauthori[sz]ed|debited|पैसे\s+(?:कट|निकल)\w*|खाते\s+से"), 2),
        (_rx(r"paise|paisa|money|bank|account|transaction|qr|link|card|पैसे|बैंक|खाता|लिंक|कार्ड"), 1),
    ],
    Category.CONSUMER: [
        (_rx(r"defective|refund|warranty|guarantee|replacement|seller|products?|delivery|delivered|orders?|overcharg\w*"
             r"|mrp|service\s+cent(?:er|re)|consumer|dukaan\w*|dukandar|shopkeeper|e-?commerce|online\s+shopping"
             r"|(?:paisa|paise)\s+wapas|वारंटी|गारंटी|रिफंड|दुकानदार|दुकान|उपभोक्ता|डिलीवरी|प्रोडक्ट"), 2),
        (_rx(r"kharab\s+nikl\w*|nikla\s+kharab|खराब\s+निकल\w*|damaged|faulty"), 2),
        (_rx(r"company|kharid\w*|bought|purchase\w*|kharab|broken|खरीद\w*|खराब|कंपनी"), 1),
    ],
}

# Accepted when answering "what kind of problem is it?"
CATEGORY_NAMES: dict[Category, re.Pattern[str]] = {
    Category.MUNICIPAL: _rx(r"1|one|pehla|municipal\w*|nagar\s+nigam|nagar\s+palika|civic|नगर\s+निगम|नगरपालिका"),
    Category.ELECTRICITY: _rx(r"2|two|doosra|dusra|electricity|bijli|बिजली"),
    Category.CYBER_FRAUD: _rx(r"3|three|teesra|tisra|cyber(?:\s+fraud)?|fraud|online\s+fraud|साइबर|फ्रॉड"),
    Category.CONSUMER: _rx(r"4|four|chautha|consumer|upbhokta|shopping|product|उपभोक्ता"),
}

# ---------------------------------------------------------------------------- choice lexicons

CHOICES: dict[tuple[Category, str], dict[str, re.Pattern[str]]] = {
    (Category.MUNICIPAL, "issue_type"): {
        "streetlight": _rx(r"street\s*lights?|road\s*lights?|light|lights|batti|bulb|khamba|स्ट्रीट\s*लाइट|लाइट|बत्ती"),
        "garbage": _rx(r"garbage|kooda|kuda|kachra|kachara|trash|waste|safai|कूड़ा|कचरा|सफाई"),
        "waterlogging": _rx(r"paani\s+bhar\w*|pani\s+bhar\w*|water\s*logg\w*|flood\w*|jal\s*bharav|पानी\s+भर\w*|जलभराव"),
        "water_supply": _rx(r"water\s+supply|paani|pani|water|nal|tap|पानी|नल"),
        "drainage": _rx(r"naal[ia]|nali|nala|drains?|drainage|sewer\w*|sewage|gutter|manholes?|नाली|नाला|सीवर|गटर|मैनहोल"),
        "road": _rx(r"pot\s*holes?|gaddh?a|gaddhe|gadde|roads?|sadak|सड़क|गड्ढा"),
        "stray_animals": _rx(r"stray|awara|dogs?|kutte|cattle|आवारा|कुत्ते"),
    },
    (Category.ELECTRICITY, "issue_type"): {
        "hazard": _rx(r"(?:live|exposed|naked|hanging|loose)\s+(?:electric(?:al)?\s+)?wires?|wires?|taar|तार|करंट|spark\w*"
                      r"|current\s+(?:lag|maar|aa)\w*|electrocut\w*"),
        "billing": _rx(r"bills?|billing|बिल"),
        "meter": _rx(r"meter|मीटर"),
        "voltage": _rx(r"voltage|fluctuat\w*|वोल्टेज"),
        "outage": _rx(r"power\s*cuts?|outage|no\s+power|load\s*shedding|katauti|bijli\s+(?:nahi|nahin|nhi|gayi|chali)\w*"
                      r"|light\s+(?:nahi|nahin|nhi|chali|gayi|gai|kat)\w*|बिजली\s+(?:नहीं|गई|चली)|कटौती|transformer"),
        "connection": _rx(r"(?:new|naya)\s+connection|connection|कनेक्शन"),
    },
    (Category.CYBER_FRAUD, "fraud_type"): {
        "upi_fraud": _rx(r"upi|qr(?:\s*code)?|gpay|google\s*pay|phonepe|phone\s*pe|paytm|bhim|scan\w*|यूपीआई"),
        "otp_fraud": _rx(r"otp|ओटीपी"),
        "phishing": _rx(r"kyc|links?|sms|phishing|email|fake\s+(?:website|message)|केवाईसी|लिंक"),
        "card_fraud": _rx(r"(?:credit|debit|atm)\s+card|cards?|कार्ड"),
        "investment_scam": _rx(r"investment|invest|trading|stock|crypto|task|part[\s-]*time|job|naukri|nivesh|निवेश|नौकरी"),
        "online_shopping_fraud": _rx(r"olx|marketplace|fake\s+seller|online\s+shopping|fake\s+(?:shop|store)"),
        "loan_app_fraud": _rx(r"loan\s+app|instant\s+loan|लोन"),
    },
    (Category.CONSUMER, "problem"): {
        "defective": _rx(r"defective|kharab|broken|toota|tuta|damaged|faulty|not\s+working|kaam\s+nahi|band\s+ho\s+gaya|खराब|टूटा"),
        "refund": _rx(r"refund|(?:paisa|paise)\s+wapas|money\s+back|रिफंड"),
        "delivery": _rx(r"not\s+delivered|delivery|deliver|late|डिलीवरी"),
        "overcharging": _rx(r"overcharg\w*|extra\s+(?:charge|paise|money|maang\w*)|zyada\s+paise|mrp\s+se\s+zyada|ज्यादा\s+पैसे"),
        "warranty": _rx(r"warranty|guarantee|वारंटी|गारंटी"),
        "service": _rx(r"service|installation|repair\s+nahi|सर्विस"),
    },
    (Category.CONSUMER, "resolution"): {
        "refund": _rx(r"refund|(?:paisa|paise)\s+wapas|money\s+back|रिफंड|पैसे\s+वापस"),
        "replacement": _rx(r"replace\w*|exchange|badal\w*|naya|new\s+one|बदल\w*"),
        "repair": _rx(r"repair|theek|thik|fix|marammat|ठीक"),
        "compensation": _rx(r"compensation|harjana|muavza|muaavza|हर्जाना|मुआवजा"),
    },
}

PRODUCTS = _rx(
    r"washing\s+machine|fridge|refrigerator|mobile(?:\s+phone)?|smart\s*phone|phone|laptop|tv|television|ac|air\s+conditioner"
    r"|cooler|geyser|mixer|microwave|shoes|joote|jootey|clothes|kapde|gas\s+cylinder|cylinder|lpg|bike|scooter|car|watch"
    r"|earphones|headphones|sofa|furniture|mattress|broadband|internet|sim|recharge|insurance|flight|ticket|course"
    r"|वॉशिंग\s+मशीन|फ्रिज|मोबाइल|फोन|फ़ोन|टीवी|जूते|सिलेंडर|गैस"
)
_PURCHASE_MARKER = _rx(r"kharid\w*|bought|purchased|order\s+kiya|ordered|liya\s+tha|li\s+thi|खरीद\w*")

# Answers to "do you mean yesterday or tomorrow?"
_DAY_PAST = _rx(
    r"yesterday|day\s+before\s+yesterday|past|before|earlier|beeta(?:\s+hua)?|beete|beeti|guzra|guzre|pichla|pichhla"
    r"|pichle|ho\s+gaya|ho\s+chuka|पिछला|पिछले|बीता(?:\s+हुआ)?|गुज़रा|गुजरा|1|one|pehla"
)
_DAY_FUTURE = _rx(
    r"tomorrow|day\s+after\s+tomorrow|future|later|aane\s*wala|aanewala|agla|agle|आने\s+वाला|अगला|अगले|2|two|doosra|dusra"
)

# ---------------------------------------------------------------------------- intents

def _whole(alternation: str) -> re.Pattern[str]:
    return re.compile(rf"^(?:{alternation})$", re.IGNORECASE)


CONFIRM = _whole(
    r"(?:haan|haa|ha|han|haanji|haan\s+ji|ji\s+haan|ji|yes|yeah|yep|yup|y|ok|okay|sure|bilkul|हाँ|हां|जी\s+हाँ|जी|बिल्कुल)"
    r"(?:\s+(?:sahi\s+hai|sab\s+sahi\s+hai|theek\s+hai|thik\s+hai|correct|confirm(?:\s+karo|\s+kar\s+do)?|please|ji|सही\s+है|ठीक\s+है))?"
    r"|sahi\s+hai|sab\s+sahi\s+hai|sab\s+theek\s+hai|theek\s+hai|thik\s+hai|correct|that'?s\s+(?:right|correct)|right|all\s+correct"
    r"|confirm|confirm\s+(?:karo|kar\s+do|kardo|it|please)|please\s+confirm|submit|create\s+(?:the\s+)?ticket|ticket\s+banao"
    r"|सही\s+है|ठीक\s+है|पुष्टि\s+करें|पुष्टि"
)
DENY = _whole(r"nahi|nahin|nhi|na|no|nope|not\s+correct|sahi\s+nahi\s+hai|sahi\s+nahi|नहीं|ना|सही\s+नहीं\s+है")
CANCEL = _whole(
    r"(?:please\s+)?cancel(?:\s+(?:it|this|karo|kar\s+do|kardo|kijiye|karein|the\s+complaint|complaint|my\s+complaint|please))?"
    r"|band\s+karo|stop|rehne\s+do|chhod\s+do|chhodo|exit|quit|mujhe\s+complaint\s+nahi\s+karni|complaint\s+nahi\s+karni"
    r"|रद्द\s+करो|रद्द\s+करें|रद्द|कैंसल\s+करो|कैंसल"
)
RESTART = re.compile(
    r"start\s+over|start\s+again|restart|shuru\s+se|phir\s+se\s+shuru|fir\s+se\s+shuru|dobara\s+shuru|naye\s+sire\s+se"
    r"|new\s+complaint|nayi\s+complaint|शुरू\s+से|फिर\s+से\s+शुरू|दोबारा\s+शुरू",
    re.IGNORECASE,
)
REPEAT = _whole(
    r"(?:please\s+)?repeat(?:\s+(?:karo|kijiye|please|that|again|it))?|phir\s+se\s+(?:bolo|boliye|batao|bataiye)"
    r"|fir\s+se\s+(?:bolo|boliye|batao)|dobara\s+(?:bolo|boliye|batao|bataiye)|phir\s+se|fir\s+se|dobara|kya\s+kaha"
    r"|what\s+did\s+you\s+say|say\s+(?:that\s+)?again|come\s+again|pardon|what|kya|दोबारा\s+बोलो|फिर\s+से\s+बोलो"
    r"|दोहराइए|दोबारा|फिर\s+से|क्या\s+कहा"
)
CONFUSED = re.compile(
    r"samajh\s+(?:nahi|nahin|nhi|na)|samjha\s+(?:nahi|nhi)|samjhi\s+(?:nahi|nhi)|nahi\s+samjh\w*"
    r"|(?:don'?t|do\s+not|didn'?t|did\s+not)\s+understand|not\s+clear|confus\w*|samajh\s+mein\s+nahi"
    r"|समझ\s+नहीं|समझा\s+नहीं|समझी\s+नहीं",
    re.IGNORECASE,
)
SKIP = re.compile(
    r"^(?:skip|na|n/?a|none|nothing|no|nahi|nahin|nhi|नहीं)$"
    r"|skip|pata\s+nahi|nahi\s+pata|maloom\s+nahi|nahi\s+maloom|yaad\s+nahi|(?:don'?t|do\s+not)\s+(?:know|have|remember)"
    r"|not\s+sure|no\s+idea|not\s+available|nahi\s+hai|mere\s+paas\s+nahi|पता\s+नहीं|याद\s+नहीं|नहीं\s+है|छोड़ो|छोड़ें",
    re.IGNORECASE,
)
CORRECTION_WORDS = re.compile(
    P.tails(rf"{P.L}(?:galat|galti|wrong|incorrect|mistake|change|badal\w*|badlo|sudhar\w*|update|edit|modify"
            rf"|correct\s+(?:karna|karo|kar\s+do|it|my|this|that)|correction|गलत|गलती|बदल\w*|सुधार\w*){P.R}"),
    re.IGNORECASE,
)
_CORRECTION_FILLERS = {
    "galat", "galti", "wrong", "incorrect", "mistake", "change", "badalna", "badlo", "badal", "sudharna", "sudhar",
    "update", "edit", "modify", "correct", "correction", "hai", "h", "tha", "thi", "ho", "gaya", "gayi", "gai",
    "ye", "yeh", "it", "is", "was", "this", "that", "my", "mera", "meri", "mere", "answer", "jawab", "jawaab",
    "maine", "mene", "i", "sab", "kuch", "bilkul", "please", "pls", "the", "a", "an", "previous", "pichla", "last",
    "bataya", "batayi", "bola", "boli", "likha", "diya", "di", "karna", "karo", "kar", "do", "hai.", "want", "to",
    "need", "chahta", "chahti", "hoon", "hu", "hun", "me", "ji", "sorry", "oh", "arre", "are", "nahi", "no",
    "गलत", "गलती", "है", "था", "थी", "मैंने", "बदलना", "बदलें", "सुधारना", "जवाब", "यह", "ये",
}

TARGET_KEYWORDS: list[tuple[str, re.Pattern[str]]] = [
    ("consumer_number", _rx(r"consumer\s*(?:no\.?|number|num)|account\s*(?:no\.?|number)|ca\s*(?:no\.?|number)"
                            r"|connection\s*(?:no\.?|number)|k\s*number|उपभोक्ता\s*(?:संख्या|नंबर)")),
    ("reference", _rx(r"reference(?:\s*(?:no\.?|number|id))?|ref(?:\s*(?:no\.?|number|id))?|utr|rrn"
                      r"|transaction\s*(?:id|no\.?|number)|txn\s*(?:id|no\.?)?|रेफरेंस")),
    ("location", _rx(r"location|address|jagah|jagha|area|ward|sheher|shehar|city|district|zila|इलाका|इलाके|जगह|शहर|वार्ड|पता\s+(?:गलत|बदल)")),
    ("amount", _rx(r"amount|rakam|raqam|paise|paisa|rupaye|rupees|money|रकम|राशि|पैसे")),
    ("duration", _rx(r"duration|kab\s+se|kitne\s+(?:din|samay|time)\s+se|since\s+when|how\s+long|कब\s+से")),
    ("date", _rx(r"date|dates|tareekh|tarikh|tithi|time|samay|waqt|kab|when|तारीख|तारीख़|दिनांक|समय|कब")),
    ("company", _rx(r"company|seller|brand|dukaan|dukandar|shop|store|कंपनी|दुकान|विक्रेता")),
    ("product", _rx(r"product|saman|samaan|saamaan|item|cheez|सामान|उत्पाद")),
    ("resolution", _rx(r"resolution|solution|samadhan|demand|समाधान")),
    ("issue", _rx(r"problem|samasya|issue|dikkat|pareshani|fraud\s+type|type|prakar|समस्या|प्रकार")),
    ("category", _rx(r"category|shreni|vibhag|department|श्रेणी|विभाग")),
]

_END_FILLER = re.compile(r"(?:\s+(?:hai|h|tha|thi|the|hain|ho|thaa|है|था|थी|थे))+$", re.IGNORECASE)
_VALUE_FILLERS = {"", "batayi", "bataya", "likha", "diya", "bola", "hai", "tha", "galat", "wrong", "ho", "gaya", "it", "is"}

_HINGLISH_MARKERS = {
    "hai", "hain", "nahi", "nahin", "nhi", "mera", "meri", "mere", "hamara", "hamari", "humara", "ka", "ki", "ke",
    "se", "mein", "ko", "kya", "kab", "kaise", "gaya", "gayi", "gaye", "raha", "rahi", "rahe", "tha", "thi", "bahut",
    "aur", "bhi", "kuch", "koi", "abhi", "kal", "aaj", "paisa", "paise", "bijli", "paani", "pani", "kharab", "karo",
    "kijiye", "bataiye", "haan", "wala", "wali", "liye", "diya", "yeh", "woh", "hua", "hui", "aaya", "aayi", "nikla",
    "gali", "sadak", "jagah", "din", "mahine", "saal", "kat", "ho", "kooda", "kachra", "light", "wapas",
}


class MockProvider(AIProvider):
    name = "mock"

    # ------------------------------------------------------------------ language
    def detect_language(self, text: str) -> Language:
        letters = [c for c in text if c.isalpha()]
        dev = sum(1 for c in text if "\u0900" <= c <= "\u097f")
        if letters and dev / len(letters) > 0.3:
            return Language.HI
        words = re.findall(r"[a-z]+", text.lower())
        hits = sum(1 for w in words if w in _HINGLISH_MARKERS - {"light"})
        if words and (hits >= 2 or (hits >= 1 and hits / len(words) >= 0.15)):
            return Language.HINGLISH
        return Language.EN

    # ------------------------------------------------------------------ category
    def classify(self, text: str, *, answering_category_question: bool = False) -> Classification:
        t = P.low(text)
        scores = {cat: float(sum(w for pat, w in lex if pat.search(t))) for cat, lex in CATEGORY_LEXICON.items()}
        if answering_category_question:
            for cat, pat in CATEGORY_NAMES.items():
                if pat.search(t):
                    scores[cat] += 3
        ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
        (top_cat, top), (_, second) = ranked[0], ranked[1]
        threshold = 1 if answering_category_question else 2
        if top >= threshold and top - second >= 1:
            return Classification(top_cat, round(top / (top + second), 2), scores)
        return Classification(None, round(top / (top + second), 2) if top else 0.0, scores)

    # ------------------------------------------------------------------ intents
    def detect_intent(self, text: str) -> Intent:
        t = re.sub(r"[.!?,।]+", " ", P.low(text)).strip()
        t = re.sub(r"\s+", " ", t)
        if RESTART.search(t):
            return Intent.RESTART
        if CANCEL.match(t):
            return Intent.CANCEL
        if CONFUSED.search(t):
            return Intent.CONFUSED
        if REPEAT.match(t):
            return Intent.REPEAT
        if CORRECTION_WORDS.search(t):
            return Intent.CORRECT
        corr = self.parse_correction(text)
        if corr.target and corr.new:
            return Intent.CORRECT
        if CONFIRM.match(t):
            return Intent.CONFIRM
        if SKIP.search(t) and not DENY.match(t):
            return Intent.SKIP
        if DENY.match(t):
            return Intent.DENY
        return Intent.NONE

    def correction_remainder(self, text: str) -> str:
        words = re.sub(r"[.!?,।]+", " ", P.low(text)).split()
        return " ".join(w for w in words if w not in _CORRECTION_FILLERS)

    def parse_correction(self, text: str) -> CorrectionRequest:
        t = P.normalize(text)
        target = None
        rest = t
        for name, pat in TARGET_KEYWORDS:
            if m := pat.search(t):
                target = name
                rest = (t[: m.start()] + " " + t[m.end():]).strip()
                break

        rest = re.sub(r"^(?:my|mera|meri|the|aapne|maine)\s+", "", rest, flags=re.IGNORECASE).strip(" ,")
        old = new = None
        patterns = [
            r"^(?P<old>.+?)\s+(?:nahi|nahin|nhi|नहीं)\s*[,;]?\s+(?:balki\s+|but\s+|it\s+(?:is|was)\s+|asal\s+mein\s+)?(?P<new>.+)$",
            r"^(?:not)\s+(?P<old>.+?)\s*[,;]\s*(?:but\s+|it\s+(?:is|was)\s+)?(?P<new>.+)$",
            r"(?:galat|wrong|incorrect|गलत)\s*(?:hai|h|tha|thi|है|था)?\s*[,.;:\-]\s*(?:it\s+(?:is|was|should\s+be)\s+"
            r"|sahi\s+(?:hai|h|wala\s+hai)\s+|the\s+correct\s+one\s+is\s+|correct\s+is\s+|asal\s+mein\s+|actually\s+)?(?P<new>.+)$",
            r"(?:sahi|correct|actual|right|सही)\s+(?:wala\s+|one\s+|value\s+)?(?:hai|h|is|है|:)\s*(?P<new>.+)$",
            r"(?:change|update|badal\w*|set)\s+(?:\w+\s+)?(?:it\s+)?(?:to|into|ko)\s+(?P<new>.+)$",
            r"^(?:to|ko)\s+(?P<new>.+)$",
            r"^(?P<new>.+?)\s+(?:kar\s*do|kardo|karo|kar\s+dijiye|kijiye|hona\s+chahiye|honi\s+chahiye|should\s+be)$",
            r"(?:^|\s)(?:is|should\s+be|=|:)\s+(?P<new>.+)$",
        ]
        for pat in patterns:
            if m := re.search(pat, rest, re.IGNORECASE):
                gd = m.groupdict()
                old = self._clean_value(gd.get("old"))
                new = self._clean_value(gd.get("new"))
                if new:
                    break
        return CorrectionRequest(target=target, old=old, new=new)

    @staticmethod
    def _clean_value(v: str | None) -> str | None:
        if not v:
            return None
        v = _END_FILLER.sub("", v.strip(" .,!?।")).strip(" .,!?।")
        if v.lower() in _VALUE_FILLERS or CORRECTION_WORDS.fullmatch(v):
            return None
        return v

    # ------------------------------------------------------------------ extraction
    def extract(self, text: str, category: Category, now: datetime) -> dict[str, Any]:
        out: dict[str, Any] = {}

        def put(key: str, value: Any) -> None:
            if value is not None:
                out[key] = value

        loc = P.extract_location(text)
        if category is Category.MUNICIPAL:
            put("issue_type", self._choice(category, "issue_type", text))
            put("location", loc)
            put("duration", P.parse_duration(text, strict=True))
        elif category is Category.ELECTRICITY:
            put("issue_type", self._choice(category, "issue_type", text))
            put("consumer_number", P.parse_account_number(text, strict=True))
            put("location", loc)
            put("duration", P.parse_duration(text, strict=True))
            put("billing_period", P.parse_month_period(text) if out.get("issue_type") == "billing" else None)
        elif category is Category.CYBER_FRAUD:
            put("fraud_type", self._choice(category, "fraud_type", text))
            put("amount", P.parse_amount(text, strict=True))
            put("incident_at", self._definite_when(text, now))
            put("transaction_ref", P.parse_reference(text, strict=True))
            put("city", P.find_city(text))
        elif category is Category.CONSUMER:
            if m := PRODUCTS.search(P.normalize(text)):
                out["product"] = m.group(0)
            if m := re.search(r"\b(?:from|by|brand|company)\s+([A-Z][\w&.\-]*(?:\s+[A-Z][\w&.\-]*){0,2})", P.normalize(text)):
                out["company"] = m.group(1)
            put("problem", self._choice(category, "problem", text))
            if _PURCHASE_MARKER.search(P.low(text)):
                put("purchase_date", self._definite_when(text, now))
            put("amount", P.parse_amount(text, strict=True))
            put("resolution", self._choice(category, "resolution", text))
            put("city", P.find_city(text))
        return out

    @staticmethod
    def _definite_when(text: str, now: datetime) -> dict | None:
        value = P.parse_when(text, now, strict=True)
        return None if value is None or P.AMBIGUOUS_KEY in value else value  # never guess "kal"

    def resolve_relative_day(self, text: str) -> str | None:
        t = P.low(text)
        past = bool(_DAY_PAST.search(t))
        future = bool(_DAY_FUTURE.search(t))
        if past == future:
            return None
        return "past" if past else "future"

    def _choice(self, category: Category, field_name: str, text: str) -> str | None:
        options = CHOICES.get((category, field_name), {})
        t = P.low(text)
        best, best_hits = None, 0
        for code, pat in options.items():
            hits = len(pat.findall(t))
            if hits > best_hits:
                best, best_hits = code, hits
        return best

    # ------------------------------------------------------------------ direct answers
    def parse_answer(
        self, category: Category, field_name: str, kind: str, text: str, now: datetime, *, day_hint: str | None = None
    ) -> Parsed:
        if kind == "choice":
            code = self._choice(category, field_name, text)
            value = code or P.clean_text(text, max_len=100)
            return Parsed(value) if value else Parsed(error="invalid_text")
        if kind == "location":
            # A direct answer is the location in the citizen's own words. Only fall back to
            # pattern extraction when the answer is a long sentence.
            cleaned = P.clean_location(text)
            value = cleaned if cleaned and len(cleaned) <= 80 else (P.extract_location(text) or cleaned)
            return Parsed(value) if value else Parsed(error="invalid_location")
        if kind == "duration":
            value = P.parse_duration(text) or P.clean_text(text, max_len=100)
            return Parsed(value) if value else Parsed(error="invalid_duration")
        if kind == "amount":
            value = P.parse_amount(text)
            return Parsed(value) if value is not None else Parsed(error="invalid_amount")
        if kind in ("datetime", "date"):
            value = P.parse_when(text, now, day_hint=day_hint)
            if value is None:
                return Parsed(error="invalid_date")
            if P.AMBIGUOUS_KEY in value:
                return Parsed(value={"word": value[P.AMBIGUOUS_KEY]}, error="ambiguous_day")
            if kind == "date":
                value = {**value, "precision": "date"}
            return Parsed(value)
        if kind == "reference":
            value = P.parse_reference(text)
            return Parsed(value) if value else Parsed(error="invalid_reference")
        if kind == "account_number":
            value = P.parse_account_number(text)
            return Parsed(value) if value else Parsed(error="invalid_consumer_number")
        if kind == "period":
            value = P.parse_month_period(text) or P.clean_text(text, max_len=100)
            return Parsed(value) if value else Parsed(error="invalid_text")
        if kind == "product":
            m = PRODUCTS.search(P.normalize(text))
            value = P.clean_text(text, max_len=100) or (m.group(0) if m else None)
            return Parsed(value) if value else Parsed(error="invalid_text")
        value = P.clean_text(text, max_len=200)
        return Parsed(value) if value else Parsed(error="invalid_text")
