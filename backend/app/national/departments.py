"""The seven departments (docs/plan/04): subcategories, SLAs, required intake fields, helplines, wording.

This module is static configuration. Department rows in the database are seeded from it; SLA and urgency
logic reads it directly so it never depends on a DB round trip.
"""

from dataclasses import dataclass, field

from app.domain import Category, Priority


@dataclass(frozen=True)
class Subcategory:
    code: str
    en: str
    hi: str
    sla_hours: int | None = None  # overrides the department default
    priority: Priority | None = None  # minimum priority for this subcategory


@dataclass(frozen=True)
class Department:
    code: str
    code3: str  # spoken / SMS short code
    name_en: str
    name_hi: str
    short_hinglish: str
    helpline: str | None
    default_sla_hours: int
    callback_days: int
    legacy_category: Category  # value written to the legacy `category` column (4-value enum)
    subcategories: tuple[Subcategory, ...]
    # Intake fields the voice agent must collect (keys inside `fields`). "duration_unless_billing" is special-cased.
    required_fields: tuple[str, ...] = ()
    next_steps_en: str = ""
    next_steps_hi: str = ""
    national_office: tuple[str, str] | None = None  # (en, hi) when a national body handles it
    sub_by_code: dict[str, Subcategory] = field(default_factory=dict, compare=False)

    def __post_init__(self) -> None:
        self.sub_by_code.update({s.code: s for s in self.subcategories})


S = Subcategory
P = Priority

DEPARTMENTS: dict[str, Department] = {
    d.code: d
    for d in [
        Department(
            "municipal", "MUN", "Municipal services", "नगर निगम / नगर पालिका", "Nagar Nigam", "311", 168, 3,
            Category.MUNICIPAL,
            (
                S("streetlight", "Streetlight not working", "स्ट्रीट लाइट बंद"),
                S("garbage", "Garbage not collected", "कचरा नहीं उठा", 72),
                S("waterlogging", "Waterlogging", "जलभराव", 48),
                S("drainage", "Drain / sewer / open manhole", "नाली / सीवर / खुला मैनहोल", 72),
                S("road", "Pothole / damaged road", "सड़क में गड्ढा"),
                S("stray_animals", "Stray animals", "आवारा पशु"),
                S("encroachment", "Encroachment", "अतिक्रमण", 336),
                S("public_toilet", "Public toilet", "सार्वजनिक शौचालय", 72),
                S("water_supply", "Water supply (legacy)", "पानी की सप्लाई (पुरानी श्रेणी)", 72),
            ),
            ("duration",),
            "The ward office will inspect the site. Keep the landmark ready if an officer calls.",
            "वार्ड ऑफिस मौके पर जाँच करेगा। अधिकारी फ़ोन करें तो पास की पहचान वाली जगह बता दीजिए।",
        ),
        Department(
            "electricity", "ELE", "Electricity", "बिजली विभाग (DISCOM)", "Bijli vibhag", "1912", 24, 1,
            Category.ELECTRICITY,
            (
                S("outage", "Power cut", "बिजली गुल", 24),
                S("billing", "Bill dispute", "बिजली बिल की शिकायत", 720),
                S("meter", "Meter problem", "मीटर की समस्या", 72),
                S("voltage", "Low / high voltage", "वोल्टेज की समस्या", 72),
                S("hazard", "Live wire / sparking / shock", "तार / चिंगारी / करंट का खतरा", 4, P.CRITICAL),
                S("connection", "New connection", "नया कनेक्शन", 360),
                S("disconnection_reconnection", "Reconnection after payment", "भुगतान के बाद कनेक्शन", 6),
            ),
            ("duration_unless_billing",),
            "Keep your consumer / IVRS number ready. For a live wire stay 10 steps away and call 1912.",
            "बिल पर छपा उपभोक्ता क्रमांक तैयार रखें। तार गिरा हो तो 10 कदम दूर रहें और 1912 पर फ़ोन करें।",
        ),
        Department(
            "water", "WTR", "Water supply", "जल आपूर्ति विभाग", "Pani", "1916", 168, 3,
            Category.MUNICIPAL,
            (
                S("no_supply", "No water supply", "पानी नहीं आ रहा", 72),
                S("low_pressure", "Low pressure", "पानी का प्रेशर कम", 120),
                S("contaminated", "Dirty / contaminated water", "गंदा / बदबूदार पानी", 48, P.CRITICAL),
                S("pipeline_leak", "Pipeline leak", "पाइपलाइन लीक", 72),
                S("new_connection", "New water connection", "नया पानी कनेक्शन", 360),
                S("water_bill", "Water bill", "पानी का बिल", 360),
                S("tanker", "Tanker not coming", "टैंकर नहीं आया", 48),
            ),
            ("duration",),
            "Don't drink dirty water; boil it. If anyone is sick call 108.",
            "गंदा पानी पीने या खाना बनाने में न लें, उबालकर पिएँ। उल्टी-दस्त हो तो 108 पर फ़ोन करें।",
        ),
        Department(
            "cyber_fraud", "CYB", "Cyber fraud", "साइबर अपराध (1930)", "Cyber thagi", "1930", 72, 1,
            Category.CYBER_FRAUD,
            (
                S("upi_fraud", "UPI fraud", "UPI धोखाधड़ी"),
                S("otp_fraud", "OTP fraud", "OTP धोखाधड़ी"),
                S("card_fraud", "Card fraud", "कार्ड धोखाधड़ी"),
                S("phishing", "Phishing / fake KYC", "फ़र्ज़ी KYC / लिंक"),
                S("investment_scam", "Investment / task scam", "निवेश / टास्क स्कैम"),
                S("online_shopping_fraud", "Online shopping fraud", "ऑनलाइन शॉपिंग धोखा"),
                S("loan_app_fraud", "Loan app harassment", "लोन ऐप उत्पीड़न", None, P.HIGH),
                S("sextortion_threat", "Sextortion / threat", "ब्लैकमेल / धमकी", 24, P.CRITICAL),
            ),
            ("amount",),
            "Call 1930 now or report at cybercrime.gov.in, and ask your bank to block the card / UPI.",
            "अभी 1930 पर फ़ोन करें या cybercrime.gov.in पर शिकायत करें, और बैंक से कार्ड/UPI बंद करवाएँ।",
            ("National Cyber Crime Reporting Portal (I4C) – 1930", "राष्ट्रीय साइबर अपराध रिपोर्टिंग पोर्टल (I4C) – 1930"),
        ),
        Department(
            "banking", "BNK", "Banking", "बैंकिंग शिकायत", "Bank", "14448", 720, 15,
            Category.CONSUMER,
            (
                S("failed_txn_not_reversed", "Failed transaction not reversed", "पैसा कटा, वापस नहीं आया"),
                S("unauthorised_debit", "Unauthorised debit", "बिना अनुमति पैसा कटा", 240, P.HIGH),
                S("charges_dispute", "Charges dispute", "बैंक चार्ज की शिकायत"),
                S("loan_emi_recovery_harassment", "Recovery harassment", "रिकवरी एजेंट उत्पीड़न", None, P.HIGH),
                S("account_kyc_freeze", "Account frozen for KYC", "KYC के कारण खाता बंद"),
                S("pension_deposit", "Pension not credited", "पेंशन जमा नहीं हुई"),
                S("card_issue", "Card issue", "कार्ड की समस्या"),
                S("poor_service", "Poor branch service", "शाखा की खराब सेवा"),
            ),
            ("bank_name",),
            "Complain to your bank first and keep the complaint number. After 30 days you can go to the RBI Ombudsman (14448).",
            "पहले अपने बैंक में शिकायत करें और शिकायत नंबर रखें। 30 दिन में हल न हो तो RBI लोकपाल (14448) पर जा सकते हैं।",
            ("RBI Integrated Ombudsman (CMS) – 14448", "आरबीआई एकीकृत लोकपाल (CMS) – 14448"),
        ),
        Department(
            "consumer", "CNS", "Consumer", "उपभोक्ता शिकायत (1915)", "Upbhokta", "1915", 360, 7,
            Category.CONSUMER,
            (
                S("defective", "Defective product", "खराब सामान"),
                S("refund", "Refund not received", "रिफ़ंड नहीं मिला"),
                S("delivery", "Delivery problem", "डिलीवरी की समस्या"),
                S("overcharging", "Charged above MRP", "MRP से ज़्यादा पैसे"),
                S("warranty", "Warranty refused", "वारंटी में मरम्मत नहीं"),
                S("service", "Deficient service", "खराब सेवा"),
                S("ecommerce", "E-commerce complaint", "ऑनलाइन कंपनी की शिकायत"),
                S("telecom_dth", "Telecom / DTH", "मोबाइल / DTH"),
            ),
            ("company",),
            "Keep the bill or order number. National Consumer Helpline: 1915.",
            "बिल या ऑर्डर नंबर संभाल कर रखें। राष्ट्रीय उपभोक्ता हेल्पलाइन: 1915।",
            ("National Consumer Helpline – 1915", "राष्ट्रीय उपभोक्ता हेल्पलाइन – 1915"),
        ),
        Department(
            "general", "GEN", "General / other", "अन्य सरकारी विभाग", "Anya vibhag", "181", 504, 7,
            Category.MUNICIPAL,
            (
                S("ration_pds", "Ration / PDS", "राशन"),
                S("pension_scheme", "Pension scheme", "पेंशन योजना"),
                S("certificate_delay", "Certificate delay", "प्रमाण पत्र में देरी"),
                S("police_non_registration", "Police not registering", "पुलिस रिपोर्ट नहीं लिख रही", 168, P.HIGH),
                S("health_facility", "Health facility", "अस्पताल / स्वास्थ्य"),
                S("education", "Education", "शिक्षा"),
                S("other", "Other", "अन्य"),
            ),
            (),
            "Your complaint goes to the state grievance cell for the right department.",
            "आपकी शिकायत सही विभाग के लिए राज्य शिकायत प्रकोष्ठ को जाएगी।",
        ),
    ]
}

# Legacy 4-value category → department (identical codes).
CATEGORY_TO_DEPARTMENT = {c.value: c.value for c in Category}

OPEN_STATUSES = ("new", "acknowledged", "in_progress", "escalated")
TERMINAL_STATUSES = ("resolved", "rejected", "closed")

# Deadline defaults (hours) by priority: acknowledge-by, first-action-by, and a cap on resolve-by.
DEADLINES_BY_PRIORITY: dict[str, dict[str, int | None]] = {
    "critical": {"ack": 1, "first_action": 4, "resolve_cap": 12},
    "high": {"ack": 2, "first_action": 12, "resolve_cap": None},
    "medium": {"ack": 8, "first_action": 48, "resolve_cap": None},
    "low": {"ack": 24, "first_action": 72, "resolve_cap": None},
}


def subcategory_label(department: str | None, sub: str | None, lang: str = "en") -> str | None:
    if not sub:
        return None
    dept = DEPARTMENTS.get(department or "")
    s = dept.sub_by_code.get(sub) if dept else None
    if s is None:
        return sub.replace("_", " ")
    return s.hi if lang == "hi" else s.en


def required_fields_for(department: str, subcategory: str | None) -> list[str]:
    dept = DEPARTMENTS[department]
    out: list[str] = []
    for f in dept.required_fields:
        if f == "duration_unless_billing":
            out.append("billing_period" if subcategory == "billing" else "duration")
        else:
            out.append(f)
    return out
