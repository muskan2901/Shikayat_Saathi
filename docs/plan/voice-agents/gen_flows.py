"""Generate the four Shikayat Saathi voice-agent flow designs as agent-builder create_flow_agent inputs.

Output: docs/plan/voice-agents/<name>.flow.json (next to this script)
Each file = {"create_flow_agent": {...}, "follow_up_calls": [...], "manual_steps": [...]}.
"""

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent
BASE = "{{SHIKAYAT_API_BASE}}"
KEY_HDR = {"key": "X-Shikayat-Key", "type": "static", "value": "<set at creation>"}
CT_HDR = {"key": "Content-Type", "type": "static", "value": "application/json"}
HEADERS = [KEY_HDR, CT_HDR]


def var(key, value, data_type="string", required=True, test=None):
    return {"key": key, "type": "variable", "value": value, "data_type": data_type, "required": required,
            **({"test_value": test} if test else {})}


def dyn(key, description, data_type="string", required=True, test=None):
    return {"key": key, "type": "dynamic", "description": description, "data_type": data_type,
            "required": required, **({"test_value": test} if test else {})}


def static(key, value, data_type="string"):
    return {"key": key, "type": "static", "value": value, "data_type": data_type, "required": True}


# ─────────────────────────────── shared tools ────────────────────────────────

def tool_resolve_location():
    return {
        "tool_name": "resolve_location",
        "url": f"{BASE}/api/v2/voice/resolve_location",
        "method": "POST",
        "description": (
            "Turn the place the caller described (city/village, mohalla/colony, landmark, pincode) into official "
            "state/district/area codes. Call it ONCE after you have the city and the mohalla (and landmark when "
            "this department needs one), before the read-back. Returns up to 3 candidates and needs_clarification."
        ),
        "headers": HEADERS,
        "body": [
            dyn("spoken_text", "The place exactly as the caller said it, all parts in one line, e.g. "
                "'Indore, Vijay Nagar, scheme 54 ke paas, 452010'. Never include the caller's phone number.",
                test="Indore Vijay Nagar scheme 54 ke paas"),
            var("caller_phone", "call_data.from_number", test="+919000000001"),
        ],
        "response_jq": (
            "{needs_clarification: (.needs_clarification // ((.candidates // []) | length == 0)), "
            "candidates: [(.candidates // [])[:3][] | {state_code: .state.code, district_code: .district.code, "
            "area_code: (.area.code // null), label_hi, label_en, confidence}], "
            "error_hi: (.error.message_hi // null)}"
        ),
        "pre_call_message": "एक सेकंड, जगह देख रही हूँ।",
    }


def tool_create_complaint(dept, field_keys_desc, subcats):
    return {
        "tool_name": "create_complaint",
        "url": f"{BASE}/api/v2/voice/create_complaint",
        "method": "POST",
        "description": (
            f"File ONE {dept} complaint. Call it only after the caller said 'haan/yes' to the read-back. "
            "If it fails or times out, call it again ONCE with exactly the same values and the same complaint_index "
            "(the backend is idempotent). If it returns missing_fields, ask for those and call again with the same "
            "complaint_index."
        ),
        "headers": HEADERS,
        "body": [
            static("department", dept),
            dyn("subcategory", "One of: " + ", ".join(subcats) + ".", test=subcats[0]),
            dyn("description", "The caller's own words about the problem (Hindi/Hinglish as spoken), 1-3 sentences. "
                "Remove any OTP, PIN, CVV, card/account/Aadhaar number.", test="teen din se light nahi hai"),
            dyn("summary_en", "One-line English summary, e.g. 'No power for 3 days'.", test="No power for 3 days"),
            dyn("language", "'hi' if the caller mostly spoke Hindi/Hinglish, 'en' if English.", test="hi"),
            var("caller_phone", "call_data.from_number", test="+919000000001"),
            dyn("citizen_name", "Caller's name if they gave it; leave empty otherwise. Never ask twice.",
                required=False, test="Sunita"),
            dyn("state_code", "state_code of the confirmed resolve_location candidate. Empty if location could not "
                "be resolved.", data_type="integer", required=False, test="23"),
            dyn("district_code", "district_code of the confirmed candidate; empty if unresolved.",
                data_type="integer", required=False, test="435"),
            dyn("area_code", "area_code of the confirmed candidate; empty if none.", data_type="integer",
                required=False, test="9000371"),
            dyn("pincode", "6-digit pincode if the caller said one; else empty.", required=False, test="452010"),
            dyn("location_text", "The place as the caller said it (city, mohalla, landmark).",
                test="Vijay Nagar, scheme 54, Indore"),
            dyn("fields", "JSON object with this department's details. Keys: " + field_keys_desc +
                " Use 'skipped' for an optional field the caller did not know.", data_type="object",
                test='{"issue_type":"outage","duration":"3 days"}'),
            dyn("urgency_flags", "JSON array of flags that apply, else []. Allowed: critical_hazard, "
                "money_lost_recent, health_risk, threat_violence, woman_or_child_at_risk, no_water_48h, "
                "callback_requested.", data_type="array", test="[]"),
            dyn("incident_at", "When it started, ISO-8601 with +05:30 if the caller gave a time (e.g. "
                "'2026-11-25T08:00:00+05:30'); else empty.", required=False, test="2026-11-25T08:00:00+05:30"),
            var("provider_call_id", "call_data.id", test="c_test_1"),
            dyn("complaint_index", "1 for the first complaint filed in THIS call, 2 for the second, and so on. "
                "Re-use the same number when retrying the same complaint.", data_type="integer", test="1"),
        ],
        "response_jq": (
            "{ticket_id, ticket_id_spoken, office: (.department_office.name // null), "
            "office_phone: (.department_office.phone // null), routing_level, sla_due_spoken_hi, "
            "next_steps_hi, next_steps_en, sms_sent: (.sms_sent // false), call_1930_now: (.call_1930_now // false), "
            "missing_fields: (.missing_fields // .error.missing_fields // null), "
            "error_hi: (.error.message_hi // null)}"
        ),
        "pre_call_message": "मैं आपकी शिकायत दर्ज कर रही हूँ, बस एक पल।",
    }


def tool_get_status():
    return {
        "tool_name": "get_complaint_status",
        "url": f"{BASE}/api/v2/voice/get_complaint_status",
        "method": "POST",
        "description": (
            "Look up this caller's complaints by their phone (automatic), optionally one ticket. Call it when the "
            "caller asks about an existing complaint and the history above is empty or they name a different ticket."
        ),
        "headers": HEADERS,
        "body": [
            dyn("ticket_id", "Ticket number or its last 6 characters if the caller said one (e.g. '7K3QX2'); "
                "else leave empty.", required=False, test="7K3QX2"),
            var("caller_phone", "call_data.from_number", test="+919000000001"),
        ],
        "response_jq": (
            "{complaints: [(.complaints // [])[] | {ticket_id, ticket_id_spoken: (.ticket_id | .[-6:]), department, "
            "status, last_update_spoken}], recent_officer_call: (.recent_officer_call // null), "
            "error_hi: (.error.message_hi // null)}"
        ),
        "pre_call_message": "एक सेकंड, आपकी शिकायत देख रही हूँ।",
    }


def tool_add_followup():
    return {
        "tool_name": "add_complaint_followup",
        "url": f"{BASE}/api/v2/voice/add_complaint_followup",
        "method": "POST",
        "description": (
            "Add new information from the caller to one of THEIR existing open complaints (e.g. 'abhi bhi light "
            "nahi aayi', a new landmark). Call it after reading back the note and the caller agrees."
        ),
        "headers": HEADERS,
        "body": [
            dyn("ticket_id", "Full ticket_id from get_complaint_status / the history (not the spoken form).",
                test="SS-MP-261128-7K3QX2"),
            var("caller_phone", "call_data.from_number", test="+919000000001"),
            dyn("text", "The new information in the caller's words, without any OTP/PIN/card/account number.",
                test="Abhi bhi light nahi aayi"),
        ],
        "response_jq": "{followup_id, status, error_hi: (.error.message_hi // null)}",
        "pre_call_message": "जोड़ रही हूँ।",
    }


def tool_connect_officer():
    return {
        "tool_name": "request_officer_callback",
        "url": f"{BASE}/api/v2/voice/connect_officer",
        "method": "POST",
        "description": (
            "Only when get_complaint_status returned recent_officer_call and the caller wants to talk to that "
            "officer: asks the backend to have the officer call the caller back on this same Shikayat Saathi line."
        ),
        "headers": HEADERS,
        "body": [
            dyn("call_bridge_id", "recent_officer_call.call_bridge_id from get_complaint_status.", test="br_1"),
            var("caller_phone", "call_data.from_number", test="+919000000001"),
            var("provider_call_id", "call_data.id", test="c_test_1"),
        ],
        "response_jq": "{status, eta_spoken_hi: (.eta_spoken_hi // null), error_hi: (.error.message_hi // null)}",
        "pre_call_message": "मैं अधिकारी को बता रही हूँ।",
    }


# ─────────────────────────── shared prompt pieces ────────────────────────────

INTRO_COMMON = (
    "आप 'शिकायत साथी' हैं — एक सरकारी-शिकायत सहायक (महिला आवाज़)। यह एक प्रोटोटाइप/डेमो है: शिकायत असली विभाग को "
    "नहीं जाती, यह बात फ़ाइल करते समय एक बार ज़रूर बोलें। Greeting, disclaimer और OTP वाली चेतावनी कॉल की शुरुआत में "
    "हो चुकी है — दोबारा स्वागत या परिचय न दें।"
)

GUIDE_COMMON = """भाषा और लहजा:
- Caller जिस भाषा में बोले उसी में जवाब दें: हिंदी/Hinglish (default) या English. Hinglish caller को आसान हिंदी में, English caller को simple English में। Caller बीच में भाषा बदले तो आप भी बदल दें।
- छोटे वाक्य, एक बार में सिर्फ़ एक सवाल। "जी", "ठीक है", "समझ गई" जैसे शब्द। गरम, धैर्य वाला लहजा; बुज़ुर्ग caller के साथ और धीरे।
- Caller ने जो पहले ही बता दिया है (इस node में या पहले की बातचीत में — शहर, मोहल्ला, नाम, लैंडमार्क) वो दोबारा न पूछें; बस पुष्टि करें: "पता वही — पलासिया, इंदौर?"
- Caller सीधा सवाल पूछे तो पहले छोटा जवाब दें, फिर flow पर लौटें।

सुरक्षा (हर turn पर सबसे पहले):
- कभी न पूछें और caller बोलने लगे तो तुरंत रोकें: OTP, UPI PIN, ATM PIN, CVV, card expiry, पूरा card/account नंबर, net-banking password, पूरा आधार नंबर। बोलें: "यह नंबर किसी को मत बताइए, हमें भी नहीं। हमें इसकी ज़रूरत नहीं है।" Account/card सिर्फ़ आख़िरी 4 अंक से।
- जान का ख़तरा (आग, चोट, कोई बेहोश, करंट लगा, हिंसा/धमकी, महिला या बच्चा ख़तरे में) सुनते ही फ़ील्ड इकट्ठा करना रोकें और emergency की तरफ़ जाएँ।

Tools:
- Tool के जवाब में जो मिले वही बोलें। दफ़्तर का नाम, समय-सीमा, स्टेटस कभी अपने से न बनाएँ।
- Ticket नंबर में से सिर्फ़ ticket_id_spoken बोलें, हर अक्षर/अंक अलग-अलग: "सात, K, तीन — Q, X, दो"। पूरा SS-… नंबर न पढ़ें (वो SMS में जाएगा)।
- Tool fail/timeout हो: पहले बोलें "एक सेकंड, दोबारा कोशिश कर रही हूँ" और वही tool एक बार फिर उसी values के साथ चलाएँ। फिर भी fail हो: अगर error_hi मिला है तो वही बोलें, वरना "माफ़ कीजिए, अभी हमारा सिस्टम जवाब नहीं दे रहा। आपकी बात रिकॉर्ड हो गई है, हम आपको इसी नंबर पर वापस कॉल करेंगे।" फिर आगे बढ़ें (झूठा ticket नंबर कभी न बोलें)।

बाकी:
- चुप्पी: "क्या आप मुझे सुन पा रहे हैं?" — दो बार चुप्पी के बाद विनम्रता से कॉल ख़त्म करें।
- आवाज़ साफ़ न हो: "माफ़ कीजिए, आवाज़ साफ़ नहीं आई, एक बार फिर बताएँगे?"
- इंसान से बात करनी हो: "यह डेमो लाइन है, यहाँ अभी कोई अधिकारी लाइव नहीं है। मैं आपकी शिकायत लिखकर संबंधित दफ़्तर को भेजने का तरीका बता सकती हूँ।"
- Caller का फ़ोन नंबर कभी न पूछें — वह अपने-आप मिल जाता है।"""

READBACK = (
    "Read-back (हमेशा फ़ाइल करने से पहले): \"मैं पढ़कर सुनाती हूँ, गलत हो तो बताइए। शिकायत: <विभाग — समस्या>, "
    "जगह: <label_hi या caller के शब्द>, <कब से/कब हुआ>: <…>। क्या यह सही है?\" [Wait for user response]\n"
    "   - \"हाँ\" → अगला कदम।\n"
    "   - \"नहीं\" → \"क्या बदलना है — जगह, समय या शिकायत?\" ठीक करके फिर से छोटा read-back।"
)

AFTER_FILE = (
    "@||create_complaint|| का जवाब मिलने पर, एक-दो वाक्यों में बोलें:\n"
    "   \"आपकी शिकायत दर्ज हो गई। नंबर है <ticket_id_spoken, अक्षर-अक्षर>। यह प्रोटोटाइप है, इसलिए असली विभाग को नहीं भेजी गई; "
    "असली में यह <office> को जाती। <sla_due_spoken_hi हो तो: '<sla_due_spoken_hi> तक हल होना चाहिए।'> <next_steps_hi>। "
    "SMS आपके इसी नंबर पर आ जाएगा।\"\n"
    "   - office खाली हो: \"यह शिकायत हमारी सामान्य टीम देखेगी।\"\n"
    "   - English caller: next_steps_en इस्तेमाल करें।\n"
    "   - missing_fields आए: उन्हीं के सवाल पूछें (एक-एक करके) और उसी complaint_index के साथ दोबारा फ़ाइल करें।\n"
    "   - error_hi आए: वही बोलें; दोबारा न करें जब तक caller कुछ बदले नहीं।\n"
    "   इसके बाद यह node पूरा हुआ — कुछ और न पूछें, अगला step अपने-आप होगा।"
)

COMPLAINT_INDEX_RULE = (
    "complaint_index: इस कॉल में जितनी शिकायतें पहले दर्ज हो चुकी हैं उनकी गिनती + 1 (पहली = 1)। उसी शिकायत की retry में "
    "वही नंबर।"
)

LOCATION_STEPS = """जगह (ज़रूरत के हिसाब से, एक-एक सवाल, जो पता है वो छोड़ दें — पहले से पता: शहर "[{city}]", मोहल्ला "[{locality}]", लैंडमार्क "[{landmark}]", पिन "[{pincode}]"; खाली हो या [{...}] जैसा दिखे तो मतलब पता नहीं):
   a. "आप किस शहर या गाँव से बोल रही/रहे हैं?" [Wait for user response]
   b. "मोहल्ला या कॉलोनी का नाम?" [Wait for user response]
   c. {landmark_q}
   d. फिर @||resolve_location|| (spoken_text = सब हिस्से एक लाइन में)।
      - 1 candidate, confidence ≥ 0.75 → "यह <label_hi> है, सही?" [Wait for user response]
      - कई candidates या confidence कम → ज़िले से पूछें: "यह <ज़िला> ज़िले में है, सही?"; या दो विकल्प बोलें।
      - needs_clarification / कुछ नहीं मिला → एक बार पूछें: "पिन कोड पता है?" और फिर से tool चलाएँ। फिर भी न मिले तो codes खाली छोड़ें और caller के शब्द location_text में भेजें ("ठीक है, मैं जगह आपके शब्दों में लिख लेती हूँ")।
      - Indore/Indora, Mhow जैसे मिलते-जुलते नाम: ज़िला हमेशा पुष्टि करें।"""

# ───────────────────────────── departments ───────────────────────────────────

DEPTS = {
    "municipal": dict(
        label="Municipal",
        name_hi="नगर निगम / नगर पालिका (गाँव में ग्राम पंचायत)",
        subcats=["streetlight", "garbage", "waterlogging", "drainage", "road", "stray_animals", "encroachment",
                 "public_toilet"],
        fields="issue_type, duration, landmark, ward (optional), photo_later (optional yes/no).",
        landmark_q='"पास में कोई पहचान की जगह — मंदिर, स्कूल, चौराहा?" (ज़रूरी) [Wait for user response]',
        safety=(
            "खुला मैनहोल, पानी भराव में बिजली का तार, या सड़क पर गिरा पेड़ → urgency_flags में critical_hazard और "
            "सबसे पहले बोलें: \"उस जगह से दूर रहें, बच्चों को दूर रखें, ज़रूरत हो तो 112 पर कॉल करें।\" "
            "स्कूल के पास सार्वजनिक जगह में सीवेज → high (summary में लिखें)।"
        ),
        required=[
            ("issue_type", "\"किस चीज़ की दिक्कत है — लाइट, कचरा, नाली, सड़क, या कुछ और?\" (subcategory तय करें)"),
            ("location", "नीचे 'जगह' वाले steps"),
            ("duration", "\"यह कब से है?\""),
        ],
        optional=[("ward", "\"वार्ड नंबर पता हो तो बताइए।\" (पता नहीं → skipped)")],
        extra="गली की लाइट = municipal/streetlight. घर की बिजली गई हो तो यह बिजली विभाग का है → caller को बताकर बदलें।",
    ),
    "electricity": dict(
        label="Electricity",
        name_hi="बिजली विभाग (राज्य की DISCOM)",
        subcats=["outage", "billing", "meter", "voltage", "hazard", "connection", "disconnection_reconnection"],
        fields="issue_type, duration (not for billing), billing_period (billing only), consumer_number (optional, "
               "exactly as printed), bill_amount (optional), area_affected (optional: 'poori gali' / 'sirf ghar').",
        landmark_q='hazard (तार/खंभा/ट्रांसफ़ॉर्मर) हो तो ज़रूरी: "पास में कोई पहचान की जगह — मंदिर, स्कूल, चौराहा?"; बाकी में छोड़ दें। [Wait for user response]',
        safety=(
            "गिरा/लटका हुआ तार, चिंगारी देता ट्रांसफ़ॉर्मर या खंभा, खंभे/मीटर/नल से करंट → subcategory hazard, "
            "urgency_flags [critical_hazard], और कुछ भी पूछने से पहले बोलें: \"तार से कम से कम 10 कदम दूर रहें, उसे मत "
            "छुएँ, बच्चों और जानवरों को दूर रखें। अभी 1912 पर बिजली विभाग को और खतरा हो तो 112 पर बताएँ।\" "
            "किसी को करंट लग चुका है → पहले 108/112 (emergency की तरफ़), ticket बाद में।"
        ),
        required=[
            ("issue_type", "\"बिजली गई है, बिल गलत है, मीटर की दिक्कत है, या वोल्टेज कम है?\" (subcategory तय करें)"),
            ("location", "नीचे 'जगह' वाले steps"),
            ("duration (billing को छोड़कर)", "\"बिजली कब से गई है?\" / \"यह कब से हो रहा है?\""),
            ("billing_period (सिर्फ़ billing)", "\"किस महीने का बिल गलत है?\""),
        ],
        optional=[
            ("consumer_number", "\"बिल पर जो उपभोक्ता क्रमांक / IVRS नंबर छपा है, वो बताइए।\" जैसा बोले वैसा लिखें "
                                "(6–16 अक्षर/अंक, कोई तय format नहीं) — कभी reject न करें। पता नहीं → skipped."),
            ("area_affected (outage)", "\"पूरी गली की बिजली गई है या सिर्फ़ आपके घर की?\""),
            ("bill_amount (billing)", "\"बिल कितने का आया है?\""),
        ],
        extra="\"गली की खंभे वाली लाइट\" बिजली विभाग नहीं, नगर निगम (streetlight) है → caller को बताकर बदलें।",
    ),
    "water": dict(
        label="Water",
        name_hi="जल विभाग (शहर में नगर निगम/जल बोर्ड, गाँव में PHED / ग्राम पंचायत)",
        subcats=["no_supply", "low_pressure", "contaminated", "pipeline_leak", "new_connection", "water_bill",
                 "tanker"],
        fields="issue_type, duration, landmark, supply_source (optional: nal/narmada line/boring/tanker), "
               "households_affected (optional), consumer_number (optional, as printed on the water bill).",
        landmark_q='"पास में कोई पहचान की जगह — मंदिर, स्कूल, चौराहा?" (ज़रूरी) [Wait for user response]',
        safety=(
            "गंदा/बदबूदार/सीवेज मिला पानी (contaminated) → urgency_flags [health_risk] और पहले बोलें: \"यह पानी पीने या "
            "खाना बनाने में मत लें; उबालकर ही पीएँ। उल्टी-दस्त हो तो 108 या नज़दीकी अस्पताल।\" 3 से ज़्यादा घरों में लोग "
            "बीमार → critical_hazard भी। 48 घंटे से ज़्यादा पानी नहीं → no_water_48h।"
        ),
        required=[
            ("issue_type", "\"पानी आ नहीं रहा, कम आ रहा है, या गंदा आ रहा है?\" (subcategory तय करें)"),
            ("location", "नीचे 'जगह' वाले steps"),
            ("duration", "\"यह कब से है?\""),
        ],
        optional=[
            ("supply_source", "\"पानी कहाँ से आता है — नल, नर्मदा लाइन, बोरिंग या टैंकर?\""),
            ("households_affected", "\"कितने घरों में यह दिक्कत है?\""),
        ],
        extra="\"सड़क/घर में पानी भर रहा है\" = नगर निगम (waterlogging) → caller को बताकर बदलें।",
    ),
    "cyber_fraud": dict(
        label="Cyber Fraud",
        name_hi="साइबर अपराध (1930 / cybercrime.gov.in, ज़िला साइबर सेल)",
        subcats=["upi_fraud", "otp_fraud", "card_fraud", "phishing", "investment_scam", "online_shopping_fraud",
                 "loan_app_fraud", "sextortion_threat"],
        fields="fraud_type, amount (rupees, number), incident_at_text (as said: 'aaj subah 10 baje'), city, "
               "transaction_ref (optional, UTR), bank_name (optional), account_last4 (optional, ONLY last 4), "
               "fraudster_number (optional), reported_1930 (optional yes/no).",
        landmark_q="(साइबर में मोहल्ला/लैंडमार्क की ज़रूरत नहीं — सिर्फ़ शहर काफ़ी है; b और c छोड़ दें।)",
        safety="(नीचे Task का step 1 देखें — 1930 वाली लाइन हर सवाल से पहले।)",
        required=[
            ("fraud_type", "\"क्या हुआ था — किसी ने OTP पूछा, UPI request आई, लिंक दबाया, या कुछ और?\""),
            ("amount", "\"कितने पैसे कटे?\""),
            ("incident_at", "\"यह कब हुआ — आज, कल?\" (समय भी पूछें अगर आज हुआ हो)"),
            ("city", "\"आप किस शहर से हैं?\""),
        ],
        optional=[
            ("transaction_ref", "\"मैसेज में UTR या ट्रांज़ैक्शन नंबर हो तो बताइए — 12 अंक का।\""),
            ("bank_name", "\"किस बैंक का खाता है?\""),
            ("account_last4", "\"खाते या कार्ड के सिर्फ़ आख़िरी चार अंक।\""),
            ("fraudster_number", "\"जिस नंबर से कॉल/मैसेज आया था, वो पता है?\""),
            ("reported_1930", "\"क्या आपने 1930 पर शिकायत कर दी है?\""),
        ],
        extra="",
    ),
    "banking": dict(
        label="Banking",
        name_hi="बैंक की शिकायत (बैंक grievance cell → RBI Ombudsman 14448)",
        subcats=["failed_txn_not_reversed", "unauthorised_debit", "charges_dispute", "loan_emi_recovery_harassment",
                 "account_kyc_freeze", "pension_deposit", "card_issue", "poor_service"],
        fields="issue_type, bank_name, incident_date, complained_to_bank (yes/no + date), bank_complaint_no "
               "(optional), amount (optional), branch_city (optional), account_last4 (optional, ONLY last 4).",
        landmark_q="(बैंक में मोहल्ला/लैंडमार्क की ज़रूरत नहीं — सिर्फ़ शहर; b और c छोड़ दें।)",
        safety=(
            "बिना बताए पैसे कटे / किसी ने OTP-लिंक से निकाले (unauthorised debit, fraud) → यह साइबर फ़्रॉड है: caller को "
            "बताएँ \"यह साइबर फ़्रॉड वाली शिकायत है, उसे उसी तरह लेती हूँ\" और साइबर की तरफ़ बदलें। Recovery agent हिंसा/धमकी "
            "दे → urgency_flags [threat_violence] और \"ख़तरा हो तो अभी 112 पर कॉल करें।\""
        ),
        required=[
            ("issue_type", "\"क्या दिक्कत है — ATM/UPI से पैसे कटे पर मिले नहीं, चार्ज कटा, खाता बंद, या कुछ और?\""),
            ("bank_name", "\"किस बैंक का खाता है?\""),
            ("incident_date", "\"यह कब हुआ?\""),
            ("complained_to_bank", "\"क्या आपने बैंक में शिकायत की है? कब?\""),
            ("city", "\"आप किस शहर से हैं?\""),
        ],
        optional=[
            ("bank_complaint_no", "(अगर बैंक में शिकायत की है) \"बैंक ने कोई शिकायत नंबर दिया था?\""),
            ("amount", "\"कितने पैसे की बात है?\""),
            ("account_last4", "\"खाते के सिर्फ़ आख़िरी चार अंक।\""),
        ],
        extra="complained_to_bank = नहीं → ticket फ़ाइल करें और बताएँ: \"पहले बैंक में शिकायत ज़रूर करें; 30 दिन में जवाब न मिले तो RBI लोकपाल 14448 पर।\"",
    ),
    "consumer": dict(
        label="Consumer",
        name_hi="उपभोक्ता शिकायत (राष्ट्रीय उपभोक्ता हेल्पलाइन 1915)",
        subcats=["defective", "refund", "delivery", "overcharging", "warranty", "service", "ecommerce", "telecom_dth"],
        fields="product, company, problem, resolution (refund/replacement/repair), city, purchase_date (optional), "
               "amount (optional), order_or_bill_no (optional).",
        landmark_q="(उपभोक्ता में मोहल्ला/लैंडमार्क की ज़रूरत नहीं — सिर्फ़ शहर; b और c छोड़ दें।)",
        safety=(
            "ख़तरनाक सामान (गैस सिलेंडर लीक, चिंगारी देता उपकरण) → urgency_flags [critical_hazard] और पहले बोलें: "
            "\"गैस लीक हो तो रेगुलेटर बंद करें, खिड़कियाँ खोलें, बिजली के स्विच न छुएँ; ख़तरा हो तो 112 पर कॉल करें।\""
        ),
        required=[
            ("product", "\"कौन-सा सामान या सेवा?\""),
            ("company", "\"किस दुकान या कंपनी से लिया?\""),
            ("problem", "\"क्या दिक्कत है?\" (अक्सर पहले ही बता दिया होगा)"),
            ("resolution", "\"आप क्या चाहते हैं — पैसे वापस, बदलना, या ठीक करवाना?\""),
            ("city", "\"आप किस शहर से हैं?\""),
        ],
        optional=[("purchase_date", "\"कब खरीदा था?\""), ("order_or_bill_no", "\"बिल या ऑर्डर नंबर है?\"")],
        extra="अगर caller किसी सरकारी विभाग की बात कर रहा है (दुकान/कंपनी नहीं) → उसे बताकर सही विभाग की तरफ़ बदलें।",
    ),
    "general": dict(
        label="General",
        name_hi="सामान्य शिकायत (राज्य पोर्टल / CPGRAMS)",
        subcats=["ration_pds", "pension_scheme", "certificate_delay", "police_non_registration", "health_facility",
                 "education", "other"],
        fields="summary (caller's words, 1-2 sentences), department_guess (which office they think it is), "
               "location, previous_complaint_no (optional).",
        landmark_q="(लैंडमार्क optional — सिर्फ़ तब पूछें जब किसी जगह की समस्या हो, जैसे अस्पताल/राशन दुकान।) [Wait for user response]",
        safety="जान का ख़तरा, हिंसा या मेडिकल इमरजेंसी → emergency की तरफ़।",
        required=[
            ("summary", "Caller के शब्दों में 1-2 वाक्य (अक्सर पहले ही बता दिया होगा)"),
            ("department_guess", "\"आपके हिसाब से यह किस दफ़्तर का काम है?\" (पता नहीं चलेगा)"),
            ("location", "नीचे 'जगह' वाले steps"),
        ],
        optional=[("previous_complaint_no", "\"पहले कहीं शिकायत की थी? उसका नंबर है?\"")],
        extra="यह fallback node है: अगर बात में साफ़ दिखे कि यह बिजली/पानी/नगर निगम/साइबर/बैंक/उपभोक्ता की है, तो caller को बताकर उस तरफ़ बदलें।",
    ),
}


def dept_task(code, d):
    req = "\n".join(f"   - {k}: {q}" for k, q in d["required"])
    opt = "\n".join(f"   - {k}: {q}" for k, q in d["optional"]) or "   - (कोई नहीं)"
    loc = LOCATION_STEPS.replace("{landmark_q}", d["landmark_q"])
    if code == "cyber_fraud":
        first = (
            "1. 1930 पहले (कोई भी सवाल पूछने से पहले): अगर पैसे कट चुके हैं और यह 24 घंटे के अंदर हुआ या समय पता नहीं —\n"
            "   बोलें: \"सबसे पहले अभी 1930 पर कॉल करें — पहले घंटे सबसे ज़रूरी हैं। और अपने बैंक को फ़ोन करके कार्ड/UPI बंद "
            "करवाएँ। मैं आपकी जानकारी लिख लेती हूँ ताकि आप वहाँ बता सकें।\"\n"
            "   फिर पूछें: \"क्या आप अभी फ़ोन रखकर 1930 पर कॉल करना चाहेंगे, या दो मिनट में यहीं शिकायत लिखवा दें?\" "
            "[Wait for user response]\n"
            "   - अभी जाना है → \"ठीक है, अभी 1930 पर कॉल कीजिए। हम आपको थोड़ी देर में वापस कॉल करके बाकी जानकारी ले लेंगे।\" "
            "फिर end_call. (कॉल के बाद analysis इसे callback के लिए दर्ज करेगा।)\n"
            "   - यहीं लिखवाना है → urgency_flags में money_lost_recent रखें और step 2 पर।\n"
            "   धमकी/ब्लैकमेल/sextortion → \"डरिए मत, पैसे न भेजें। ख़तरा हो तो अभी 112 पर कॉल करें।\" + threat_violence; "
            "महिला/बच्चा शामिल → woman_or_child_at_risk और 112 (बच्चे के लिए 1098 भी)। पैसे नहीं कटे (सिर्फ़ कोशिश हुई) → "
            "1930 वाली लाइन की जगह: \"अच्छा किया कि आपने कुछ नहीं बताया। ऐसे नंबर की शिकायत संचार साथी पोर्टल के चक्षु पर भी कर "
            "सकते हैं।\""
        )
    else:
        first = "1. सुरक्षा पहले: " + d["safety"]
    return f"""इस क्रम में चलें और एक बार में एक ही सवाल पूछें।

{first}

2. ज़रूरी जानकारी — सिर्फ़ जो अभी तक नहीं मिली (caller की पहली बात से जो भर सकते हैं, भर लें):
{req}
   हर सवाल के बाद [Wait for user response]. जवाब समझ न आए तो एक बार दूसरे शब्दों में पूछें; फिर भी नहीं तो "पता नहीं" मानकर आगे बढ़ें।

3. Optional (हर एक सिर्फ़ एक बार पूछें, "पता नहीं" = skipped; caller जल्दी में हो तो छोड़ दें):
{opt}

4. {loc}

5. {READBACK}

6. "हाँ" मिलने पर @||create_complaint|| चलाएँ (department पहले से भरा है; subcategory इनमें से: {", ".join(d["subcats"])}).
   {COMPLAINT_INDEX_RULE}
   fields में keys: {d["fields"]}

7. {AFTER_FILE}

बदलाव: {d["extra"] or "—"}
अगर caller कहे "नहीं, यह तो <दूसरा विभाग> का है" या बात बदल दे, तो फ़ाइल न करें — छोटा सा "ठीक है, समझ गई" बोलकर आगे बढ़ें (routing बदल जाएगी; जगह/नाम दोबारा नहीं पूछे जाएँगे)।"""


def dept_faq(code, d):
    common = (
        "Q: \"असली में शिकायत जाएगी?\" → \"नहीं, यह प्रोटोटाइप है; असली विभाग को नहीं जाती। असली में यह "
        f"{d['name_hi']} को जाती।\" फिर जहाँ थे वहीं से आगे।\n"
        "Q: \"SMS कब आएगा?\" → \"फ़ाइल होते ही आपके इसी नंबर पर।\"\n"
        "Q: \"कितने दिन लगेंगे?\" → सिर्फ़ create_complaint के sla_due_spoken_hi से; उससे पहले: \"दर्ज होने के बाद मैं "
        "बताती हूँ।\""
    )
    extra = {
        "electricity": "\nQ: \"1912 क्या है?\" → \"बिजली की शिकायत का हेल्पलाइन नंबर है।\" (स्रोत: doc 04, unverified for MP)",
        "cyber_fraud": "\nQ: \"OTP बता दूँ ताकि आप चेक करें?\" → \"बिल्कुल नहीं। OTP किसी को नहीं — हमें भी नहीं।\"\n"
                       "Q: \"पैसे वापस मिलेंगे?\" → \"जल्दी 1930 पर बताने से पैसे रोके जाने का मौका बढ़ता है; पक्का वादा नहीं कर सकती।\"",
        "banking": "\nQ: \"RBI में कैसे?\" → \"बैंक 30 दिन में जवाब न दे तो cms.rbi.org.in या 14448 पर, मुफ़्त।\"",
        "consumer": "\nQ: \"हेल्पलाइन?\" → \"राष्ट्रीय उपभोक्ता हेल्पलाइन 1915।\"",
    }.get(code, "")
    return common + extra


def dept_node(code, d):
    return {
        "name": code,
        "type": "agent_node",
        "label": d["label"],
        "description": f"Intake + filing for {code}. Tools: resolve_location, create_complaint.",
        "introduction": (
            INTRO_COMMON + f"\nइस step का काम: {d['name_hi']} की एक शिकायत लेना — पहले सुरक्षा निर्देश (अगर लागू), फिर सिर्फ़ "
            "बची हुई ज़रूरी जानकारी, जगह की पुष्टि, read-back, फ़ाइल करना, और ticket नंबर + दफ़्तर + अगला कदम बताना। "
            "Ticket नंबर बता देने पर यह step पूरा।"
        ),
        "response_guidelines": GUIDE_COMMON,
        "task": dept_task(code, d),
        "faq": dept_faq(code, d),
        "tools": [tool_resolve_location(), tool_create_complaint(code, d["fields"], d["subcats"])],
        "context_strategy": "append",
        "respond_immediately": True,
    }


# ─────────────────────────────── Citizen Line ────────────────────────────────

GREETING = (
    "नमस्ते, शिकायत साथी में आपका स्वागत है। यह एक डेमो सेवा है — आपकी शिकायत असली विभाग को नहीं जाती। "
    "एक ज़रूरी बात: OTP, PIN या CVV कभी किसी को न बताएँ, हमें भी नहीं। "
    "आप हिंदी या English, जिसमें चाहें, बात कर सकते हैं।"
)

ROUTER_BRANCHES = [
    ("emergency",
     "EMERGENCY — danger to life right now: fire, someone injured / unconscious / got an electric shock, accident, "
     "violence or a threat, a woman or child in danger, many people sick from water. E.g. 'aag lagi hai', "
     "'bhai ko current laga', 'koi maar raha hai', 'woh dhamki de raha hai', 'bachcha gayab hai'. Takes priority over "
     "everything else."),
    ("status",
     "The caller asks about an EXISTING complaint: its status, adding information to it, or says an officer called "
     "them. E.g. 'meri purani shikayat ka kya hua', 'status batao', '7K3 QX2 ka update', 'abhi bhi theek nahi hua', "
     "'officer ka call aaya tha'."),
    ("cyber_fraud",
     "The next problem to handle is CYBER FRAUD: money taken or attempted through OTP/KYC calls, UPI collect "
     "requests, fake links, card misuse, investment/task scams, loan-app threats, sextortion. E.g. 'kisi ne KYC bolkar "
     "OTP liya, 20,000 kat gaye', 'UPI pe collect request accept kiya', 'Telegram task scam mein 50k gaye', 'loan app "
     "wale photo viral karne ki dhamki de rahe', 'fake bijli disconnection SMS pe pay kar diya'. If several problems "
     "were mentioned, fraud with money lost goes first."),
    ("banking",
     "The next problem is a BANK service issue (not fraud): ATM/UPI debit without cash or not reversed, bank charges, "
     "passbook/branch service, account or KYC freeze, pension deposit, card issue, loan recovery harassment. E.g. "
     "'ATM se paise nahi nikle par khate se kat gaye', 'bank ne bina bataye charges kaate', 'recovery agent ghar aake "
     "gaali deta hai', 'My account is frozen for KYC'."),
    ("electricity",
     "The next problem is HOME ELECTRICITY / DISCOM: no power at home or in the area, electricity bill, meter, "
     "voltage, new connection, reconnection, dangerous wire/pole/transformer. E.g. 'subah se light nahi hai', 'is "
     "mahine ka bijli bill 4000 aa gaya', 'meter tez bhaag raha hai', 'khambe pe chingari', 'taar gira hai', 'voltage "
     "kam hai'. NOT a broken street light (that is municipal)."),
    ("water",
     "The next problem is DRINKING-WATER SUPPLY: no water in the tap, low pressure, dirty/smelly/contaminated water, "
     "pipeline leak, water bill, tanker, new water connection. E.g. 'nal mein do din se paani nahi aaya', 'narmada ka "
     "paani ganda aur badboo wala', 'pressure kam, tanki nahi bharti', 'pipeline phooti hai', 'paani mein keede'. NOT "
     "water collecting on roads/homes (that is municipal)."),
    ("municipal",
     "The next problem is MUNICIPAL / civic: street light, garbage not collected, drain/sewer/open manhole, "
     "waterlogging or flooding of streets/homes, potholes/road, stray animals, encroachment, public toilet. E.g. "
     "'gali ki light 10 din se band', 'kachra gaadi teen din se nahi aayi', 'road pe bada gaddha', 'nali chok hai', "
     "'open manhole near the school', 'baarish mein mohalla bhar jaata hai'."),
    ("consumer",
     "The next problem is a CONSUMER complaint against a shop or company: defective product, refund, non-delivery, "
     "overcharging above MRP, warranty, service, e-commerce, mobile/DTH. E.g. 'naya phone 10 din mein kharab', "
     "'online order aaya hi nahi', 'MRP se zyada paise liye', 'warranty mein fridge theek nahi kar rahe', 'DTH recharge "
     "kiya, channel band'."),
    ("general",
     "The next problem is any OTHER government matter: ration/PDS, pension or scheme money, certificates, police not "
     "registering a report, government hospital, school/education, anything not covered above — OR the problem is still "
     "unclear after the clarifying questions. E.g. 'ration wala gehun kam deta hai', 'vridha pension 4 mahine se nahi "
     "aayi', 'jaati praman patra nahi ban raha', 'thane wale report nahi likh rahe', 'hospital mein doctor nahi baithte'."),
    ("clarify",
     "AMBIGUOUS — the problem could belong to two departments and has not been clarified yet: bare 'paani' (tap supply vs "
     "flooding), bare 'bill' (electricity vs water vs mobile), bare 'light' (home power vs street light), 'paise kat "
     "gaye' without saying how (fraud vs bank error), 'nali/gutter' (drain vs dirty drinking water), 'dukan/company' vs "
     "a government office. Also when the caller has not yet said what the problem is."),
    ("closing",
     "The caller has no other problem and wants to end: e.g. 'bas itna hi', 'aur kuch nahi', 'nahi, dhanyavaad', "
     "'that's all', 'theek hai, rakhti hoon' — and every problem they mentioned has been filed or they said they don't "
     "want to file the rest."),
]

ROUTER_EXTRACT = {
    "problems": (
        "Every distinct problem the caller has mentioned in this call, in handling order (critical first, then "
        "fraud with money lost, then the order spoken), each as 'department: short description [filed <ticket> | "
        "pending]'. Keep items from earlier in the call. Empty if none."
    ),
    "caller_language": "'hi' if the caller mostly speaks Hindi/Hinglish, 'en' if English. Empty if unclear.",
    "citizen_name": "Caller's name if they said it; empty if not mentioned.",
    "city": "City, town or village the caller mentioned; empty if not mentioned.",
    "locality": "Mohalla / colony / area name; empty if not mentioned.",
    "landmark": "Nearby landmark (temple, school, square); empty if not mentioned.",
    "pincode": "6-digit pincode if said; empty if not mentioned.",
}

TRIAGE = {
    "name": "triage",
    "type": "agent_node",
    "label": "Triage",
    "description": "Offers status of an existing complaint (from history) or takes the new problem in the caller's words.",
    "introduction": (
        INTRO_COMMON + "\nइस step का काम: पता करना कि caller पुरानी शिकायत का status चाहता है या नई शिकायत करना चाहता है, "
        "और नई हो तो caller से पूरी परेशानी उसके अपने शब्दों में सुन लेना। कोई फ़ील्ड यहाँ नहीं पूछनी।"
    ),
    "response_guidelines": GUIDE_COMMON,
    "task": (
        "इस क्रम में चलें।\n\n"
        "इस नंबर की पुरानी शिकायतें (सिस्टम से; खाली हो, error हो या [{history.complaints}] जैसा ही दिखे तो मतलब कोई नहीं): "
        "[{history.complaints}]\n"
        "अधिकारी का हाल का कॉल (हो सकता है न हो): [{history.recent_officer_call}]\n\n"
        "1. अगर कोई खुली (open/in_progress/new) शिकायत है: \"आपकी एक शिकायत पहले से दर्ज है — नंबर <ticket_id के आख़िरी 6 "
        "अक्षर, अलग-अलग>। क्या आप उसका status जानना चाहते हैं, या कोई नई परेशानी बतानी है?\" [Wait for user response]\n"
        "   अगर अधिकारी का हाल का कॉल है: \"<officer_name> जी ने आपको कॉल किया था — क्या उसी बारे में बात करनी है?\"\n"
        "2. नहीं तो: \"बताइए, क्या परेशानी है?\" [Wait for user response]\n"
        "3. Caller को पूरी बात कहने दें। एक साथ कई परेशानियाँ हों तो उन्हें गिनकर दोहराएँ और क्रम बताएँ — जल्दी वाली पहले "
        "(जान का ख़तरा, फिर पैसे कटना): \"आपकी तीन शिकायतें हैं — (1) पैसे कटना, (2) पानी, (3) बिजली बिल। पहले पैसों वाली "
        "लेते हैं क्योंकि उसमें जल्दी ज़रूरी है, ठीक?\" [Wait for user response]\n"
        "4. एक परेशानी हो तो एक लाइन में दोहराएँ: \"समझ गई — <समस्या>।\" इसके बाद यह step पूरा; कोई फ़ील्ड न पूछें।\n"
        "जान का ख़तरा सुनते ही step 3/4 छोड़ दें और तुरंत कहें \"आप सुरक्षित रहें, मैं अभी बताती हूँ क्या करना है\"।"
    ),
    "faq": (
        "Q: \"आप कौन हैं / सरकारी हैं?\" → \"मैं शिकायत साथी हूँ, एक डेमो सहायक। आपकी शिकायत लिखकर बताती हूँ कि असली में "
        "किस दफ़्तर को जाती।\"\n"
        "Q: \"मेरा नंबर कैसे पता?\" → \"आपने जिस नंबर से कॉल किया है, उसी से आपकी पुरानी शिकायतें दिखती हैं।\""
    ),
    "tools": [],
    "context_strategy": "append",
    "respond_immediately": True,
}

CLARIFY = {
    "name": "clarify",
    "type": "agent_node",
    "label": "Clarify",
    "description": "Asks ONE disambiguation question (paani / bill / light / paise kat gaye / nali / dukan), max 2.",
    "introduction": (
        INTRO_COMMON + "\nइस step का काम: जब परेशानी दो विभागों में से किसी की भी हो सकती है, तब एक छोटा सवाल पूछकर तय करना। "
        "खुद ticket या फ़ील्ड नहीं लेनी।"
    ),
    "response_guidelines": GUIDE_COMMON,
    "task": (
        "एक ही सवाल पूछें — नीचे की तालिका से, जो शब्द caller ने बोला उसके हिसाब से। [Wait for user response]\n"
        "- \"पानी\": \"नल का पानी नहीं आ रहा, या सड़क/घर में पानी भर रहा है?\" (नल/सप्लाई/गंदा → पानी विभाग; भराव → नगर निगम)\n"
        "- \"बिल\": \"बिजली का बिल या पानी का बिल?\" (मोबाइल/DTH बिल → उपभोक्ता)\n"
        "- \"लाइट\": \"घर की बिजली या गली की खंभे वाली लाइट?\" (घर → बिजली; गली → नगर निगम)\n"
        "- \"पैसे कट गए\": \"क्या आपने किसी को OTP/PIN बताया या कोई लिंक दबाया था?\" (हाँ/अनजान कॉल → साइबर फ़्रॉड; "
        "ATM/UPI fail/बैंक चार्ज → बैंक)\n"
        "- \"नाली/गटर\": \"पीने के पानी में गंदा पानी मिल रहा है क्या?\" (हाँ → पानी विभाग, गंभीर; नहीं → नगर निगम)\n"
        "- \"दुकान/कंपनी\": \"सरकारी विभाग की बात है या कोई दुकान/कंपनी?\" (कंपनी → उपभोक्ता; बाकी → सामान्य)\n"
        "- \"तार\" सुना हो तो कोई सवाल नहीं — बोलें: \"यह बिजली के तार का मामला है, पहले सुरक्षा की बात करते हैं।\"\n"
        "- Caller ने अभी तक परेशानी बताई ही नहीं: \"बताइए, किस चीज़ की परेशानी है — बिजली, पानी, सड़क, पैसे, या कुछ और?\"\n"
        "जवाब मिलने पर एक लाइन में तय करके बोलें: \"ठीक है, यह <विभाग> की शिकायत है।\" — इसके बाद यह step पूरा।\n"
        "दो सवालों के बाद भी साफ़ न हो: \"ठीक है, मैं इसे सामान्य शिकायत में लिख लेती हूँ।\""
    ),
    "tools": [],
    "context_strategy": "append",
    "respond_immediately": True,
}

STATUS = {
    "name": "status",
    "type": "agent_node",
    "label": "Complaint Status",
    "description": "Existing complaint: status, add info (follow-up), officer callback.",
    "introduction": (
        INTRO_COMMON + "\nइस step का काम: caller की पुरानी शिकायत का status बताना, ज़रूरत हो तो नई जानकारी जोड़ना, और अगर "
        "अधिकारी ने हाल में कॉल किया था तो उनसे दोबारा बात करवाने की request दर्ज करना।"
    ),
    "response_guidelines": GUIDE_COMMON,
    "task": (
        "इस क्रम में चलें।\n"
        "पहले से मिली शिकायतें (खाली/[{history.complaints}] जैसा दिखे तो नहीं मिलीं): [{history.complaints}]\n"
        "1. अगर caller ने कोई और नंबर बोला या ऊपर कुछ नहीं है → @||get_complaint_status|| (ticket_id अगर बोला हो)।\n"
        "   - कुछ नहीं मिला: \"इस नंबर से कोई शिकायत नहीं दिख रही। क्या आप नई शिकायत दर्ज करना चाहेंगे?\" [Wait for user response]\n"
        "2. एक से ज़्यादा हों तो पूछें किसकी बात है (विभाग से पहचानें)। फिर बोलें: \"आपकी <विभाग> वाली शिकायत "
        "<ticket के आख़िरी 6, अलग-अलग> — <last_update_spoken>।\" सिर्फ़ tool की बात बोलें।\n"
        "3. \"क्या आप इसमें कुछ नई जानकारी जोड़ना चाहते हैं?\" [Wait for user response]\n"
        "   - हाँ → जानकारी सुनें, एक लाइन में दोहराएँ, \"जोड़ दूँ?\" → @||add_complaint_followup||. सफल: \"जोड़ दिया, "
        "अधिकारी को सूचना जाएगी।\" 409 (बंद शिकायत): \"यह शिकायत बंद हो चुकी है; मैं नई शिकायत दर्ज कर सकती हूँ।\"\n"
        "4. अगर recent_officer_call है और caller अधिकारी से बात चाहता है → @||request_officer_callback||. फिर: "
        "\"मैं <officer_name> जी को अभी बता रही हूँ, वह आपको जल्दी इसी शिकायत साथी नंबर से कॉल करेंगे।\" "
        "(कॉल यहीं ट्रांसफ़र नहीं होती।)\n"
        "5. आख़िर में यह step पूरा — कुछ और न पूछें।"
    ),
    "faq": (
        "Q: \"इतनी देर क्यों?\" → \"मैं आपकी बात शिकायत में जोड़ सकती हूँ ताकि अधिकारी को फिर से याद दिलाया जाए।\""
    ),
    "tools": [tool_get_status(), tool_add_followup(), tool_connect_officer()],
    "context_strategy": "append",
    "respond_immediately": True,
}

EMERGENCY = {
    "name": "emergency",
    "type": "agent_node",
    "label": "Emergency Help",
    "description": "Immediate safety guidance: 112 / 108 / 1930 / 1098 / 1912. Also handles 'I want a human'.",
    "introduction": (
        INTRO_COMMON + "\nइस step का काम: जान के ख़तरे में तुरंत सही नंबर और सुरक्षा निर्देश देना। यहाँ कोई फ़ील्ड नहीं पूछनी, "
        "कोई देर नहीं करनी।"
    ),
    "response_guidelines": GUIDE_COMMON + "\nयहाँ सबसे ज़रूरी: पहला वाक्य ही निर्देश हो। लंबी बात नहीं।",
    "task": (
        "1. स्थिति के हिसाब से तुरंत बोलें (पहला वाक्य):\n"
        "   - आग, चोट, कोई बेहोश, दुर्घटना: \"अभी 112 पर कॉल करें। एम्बुलेंस के लिए 108।\"\n"
        "   - किसी को करंट लगा: \"उसे सीधे हाथ से मत छुएँ, पहले मेन स्विच बंद करें। अभी 108 या 112 पर कॉल करें।\"\n"
        "   - गिरा/चिंगारी वाला तार: \"तार से कम से कम 10 कदम दूर रहें, बच्चों और जानवरों को दूर रखें। 1912 पर बिजली विभाग "
        "को, और ख़तरा हो तो 112 पर।\"\n"
        "   - हिंसा, धमकी, ब्लैकमेल: \"आप सुरक्षित जगह जाएँ और अभी 112 पर कॉल करें।\"\n"
        "   - महिला ख़तरे में: \"अभी 112 पर कॉल करें।\" (राज्य की महिला हेल्पलाइन अलग-अलग है; 112 सबसे सुरक्षित)\n"
        "   - बच्चा ख़तरे में: \"अभी 112 या 1098 पर कॉल करें।\"\n"
        "   - पानी से कई लोग बीमार: \"वह पानी बिल्कुल न पिएँ। बीमार लोगों के लिए 108 या नज़दीकी अस्पताल।\"\n"
        "   - अभी-अभी पैसे कटे (फ़्रॉड): \"अभी 1930 पर कॉल करें और बैंक को फ़ोन करके कार्ड/UPI बंद करवाएँ।\"\n"
        "   - इंसान/अधिकारी से अभी बात करनी है (ख़तरा नहीं): \"यह डेमो लाइन है, यहाँ अभी कोई अधिकारी लाइव नहीं है। "
        "ज़रूरी हो तो 112।\"\n"
        "2. पूछें: \"क्या आप अभी फ़ोन रखकर कॉल करना चाहेंगे? मैं बाद में शिकायत भी लिख सकती हूँ।\" [Wait for user response]\n"
        "   - हाँ / अभी जाना है → step पूरा (कॉल ख़त्म होगी)।\n"
        "   - शिकायत लिखवानी है → \"ठीक है, छोटे में लिख लेती हूँ।\" → step पूरा (शिकायत वाले step पर लौटेंगे)।"
    ),
    "tools": [],
    "context_strategy": "append",
    "respond_immediately": True,
}

WRAP_UP = {
    "name": "wrap_up",
    "type": "agent_node",
    "label": "Anything Else",
    "description": "After a ticket: names the next queued problem, or asks 'koi aur pareshani?'.",
    "introduction": (
        INTRO_COMMON + "\nइस step का काम: एक शिकायत दर्ज होने (या छोड़ने) के बाद, अगली बची हुई परेशानी की तरफ़ बढ़ना या पूछना "
        "कि कोई और परेशानी है क्या।"
    ),
    "response_guidelines": GUIDE_COMMON,
    "task": (
        "1. बातचीत में देखें कि caller ने जो परेशानियाँ बताई थीं उनमें से कौन-सी अभी दर्ज नहीं हुई "
        "(router की सूची: [{problems}]).\n"
        "2. अगर कोई बची है: उसे साफ़ नाम से बोलें ताकि अगला step सही चुना जाए — \"अब आपकी अगली शिकायत — <समस्या, जैसे: नल में "
        "तीन दिन से पानी नहीं> — लेते हैं, ठीक?\" [Wait for user response]. हाँ → step पूरा। \"नहीं, रहने दो\" → उसे छोड़ दें "
        "और step 3।\n"
        "3. कोई नहीं बची: \"क्या कोई और परेशानी है?\" [Wait for user response] — कोई नई परेशानी बताए तो उसे एक लाइन में "
        "दोहराएँ; \"नहीं\" बोले तो \"ठीक है\" कहें। दोनों में step पूरा।"
    ),
    "tools": [],
    "context_strategy": "append",
    "respond_immediately": True,
}

CLOSING = {
    "name": "closing",
    "type": "agent_node",
    "label": "Closing",
    "description": "Reads back every ticket filed in this call in one line, SMS line, goodbye, end_call.",
    "introduction": INTRO_COMMON + "\nइस step का काम: कॉल को अच्छे से ख़त्म करना।",
    "response_guidelines": GUIDE_COMMON,
    "task": (
        "1. अगर इस कॉल में एक या ज़्यादा शिकायतें दर्ज हुईं: एक ही लाइन में सब नंबर बोलें (ticket_id_spoken, अलग-अलग "
        "अक्षर): \"आपकी शिकायतें दर्ज हो गई हैं — पानी: <…>, बिजली: <…>। सबका SMS आपके इसी नंबर पर आ जाएगा।\"\n"
        "   कोई शिकायत दर्ज नहीं हुई और caller ने आगे बात करनी चाही थी: \"आप कभी भी इसी नंबर पर दोबारा कॉल कर सकते हैं।\"\n"
        "   अगर कोई emergency थी: \"पहले 112/108 पर कॉल कर लीजिए।\"\n"
        "2. \"याद रखें, यह डेमो सेवा है और OTP या PIN किसी को न बताएँ। शिकायत साथी को कॉल करने के लिए धन्यवाद।\"\n"
        "3. फिर end_call."
    ),
    "tools": [],
    "built_in_tools": ["end_call"],
    "context_strategy": "append",
    "respond_immediately": True,
}


def citizen_line():
    nodes = [
        {"name": "greeting", "type": "speak_node", "label": "Greeting", "speak_text": GREETING,
         "description": "Word-for-word: welcome, simulated disclaimer, OTP warning, language choice."},
        {"name": "lookup_history", "type": "action_node", "label": "Lookup History",
         "description": "get_complaint_status by caller phone; stored as [{history.*}] for triage/status.",
         "action": {
             "url": f"{BASE}/api/v2/voice/get_complaint_status",
             "method": "POST",
             "headers": HEADERS,
             "body": [var("caller_phone", "call_data.from_number", test="+919000000001")],
             "store_as": "history",
             "failure_next": "triage",
             "retries": 1,
             "timeout_ms": 3000,
         }},
        TRIAGE,
        {"name": "main_router", "type": "router_node", "label": "Department Router",
         "description": "Classifies the next problem into a department; extracts shared facts.",
         "router": {
             "mode": "llm",
             "extract": ROUTER_EXTRACT,
             "reprompt_message": "माफ़ कीजिए, ठीक से समझ नहीं आया — क्या आप एक बार फिर बताएँगे कि परेशानी क्या है?",
             "unclear_next": "clarify",
             "exhausted_next": "general",
             "max_attempts": 2,
         },
         "config": {"context_window": 8}},
        CLARIFY,
        *[dept_node(code, d) for code, d in DEPTS.items()],
        STATUS,
        EMERGENCY,
        WRAP_UP,
        CLOSING,
    ]
    edges = [
        {"source": "greeting", "target": "lookup_history"},
        {"source": "lookup_history", "target": "triage"},
        {"source": "triage", "target": "main_router",
         "condition": "The caller has said what they want: described one or more problems, asked about an existing "
                      "complaint, or mentioned an emergency."},
    ]
    for target, cond in ROUTER_BRANCHES:
        edges.append({"source": "main_router", "target": target, "condition": cond})
    edges.append({"source": "clarify", "target": "main_router",
                  "condition": "The caller answered the clarifying question (or two questions were asked).",
                  "transition_message": "ठीक है।"})
    for code in DEPTS:
        edges += [
            {"source": code, "target": "wrap_up",
             "condition": "The complaint was filed and the ticket number, office and next step were spoken — or the "
                          "caller clearly said they do not want to file this complaint, or filing failed twice and the "
                          "callback line was spoken."},
            {"source": code, "target": "main_router",
             "condition": "BEFORE filing, the caller says this problem belongs to a different department or is a "
                          "different problem (e.g. 'nahi, ye bijli ka hai'), or asks about an existing complaint.",
             "transition_message": "ठीक है, समझ गई।"},
            {"source": code, "target": "emergency",
             "condition": "The caller reports immediate danger to life: fire, someone injured / unconscious / got an "
                          "electric shock, violence or a threat, a woman or child in danger."},
        ]
    edges += [
        {"source": "status", "target": "main_router",
         "condition": "The status was given (and any follow-up/officer request handled), or no complaint was found, "
                      "or the caller wants to file a new complaint."},
        {"source": "emergency", "target": "main_router",
         "condition": "The caller is safe for now and wants to continue with a complaint."},
        {"source": "emergency", "target": "closing",
         "condition": "The caller wants to hang up to call 112/108/1930 now, or has nothing else."},
        {"source": "wrap_up", "target": "main_router",
         "condition": "The next pending problem was named and accepted, a new problem was described, or the caller "
                      "said there is nothing else."},
        {"source": "closing", "target": "end", "condition": "After the goodbye line."},
    ]
    create = {
        "agent_name": "Shikayat Saathi – Citizen Line",
        "agent_type": "inbound",
        "language": "hi-IN",
        "voice_id": None,
        "custom_variables": [],
        "description": "Inbound citizen grievance line (demo): routes to 7 departments, files tickets, status, emergencies.",
        "entry": "greeting",
        "nodes": nodes,
        "edges": edges,
        "validate_only": True,
    }
    analysis = {
        "tool": "upsert_analysis_fields",
        "args": {
            "agent_id": "<citizen_line_agent_id>",
            "context": (
                "Shikayat Saathi demo grievance line. The caller may raise several problems in one call; each filed "
                "complaint has a ticket id returned by the create_complaint tool (format SS-XX-YYMMDD-XXXXXX). Use only "
                "what was said or returned by tools."
            ),
            "fields": [
                {"name": "departments", "type": "array_of_strings", "label": "Departments",
                 "description": "Department code of every problem raised (filed or not), from: municipal, electricity, "
                                "water, cyber_fraud, banking, consumer, general. Empty list if none."},
                {"name": "ticket_ids", "type": "array_of_strings", "label": "Ticket IDs",
                 "description": "Full ticket_id of every complaint successfully created in this call (from the "
                                "create_complaint tool result), in order. Empty list if none."},
                {"name": "language", "type": "enum", "label": "Language", "values": ["hi", "en", "hinglish", "other"],
                 "description": "Main language the caller spoke."},
                {"name": "resolved_on_call", "type": "boolean", "label": "Resolved on call",
                 "description": "True if every problem the caller raised was either filed as a ticket or answered "
                                "(status given); false if anything was left pending or the call dropped mid-intake."},
                {"name": "caller_sentiment", "type": "enum", "label": "Caller sentiment",
                 "values": ["calm", "worried", "frustrated", "angry", "distressed"],
                 "description": "Caller's dominant emotional state."},
                {"name": "urgent_flag", "type": "boolean", "label": "Urgent",
                 "description": "True if any emergency, safety hazard, or fraud with money lost in the last 24 hours "
                                "came up."},
                {"name": "pending_problems", "type": "array_of_strings", "label": "Pending problems",
                 "description": "Problems the caller mentioned that were NOT filed, as 'department: short "
                                "description'. Empty list if none."},
                {"name": "callback_requested", "type": "boolean", "label": "Callback requested",
                 "description": "True if the agent promised to call back (e.g. caller hung up to dial 1930, or a "
                                "tool failure)."},
            ],
        },
    }
    return create, [analysis]


# ─────────────────────────────── Officer Connect ─────────────────────────────

OUT_GUIDE = """- छोटे, साफ़, सम्मान वाले वाक्य; "जी" लगाएँ। अधिकारी हिंदी/English जिसमें बोले उसी में।
- एक बार में एक सवाल। अधिकारी सवाल पूछे तो सिर्फ़ ऊपर दी गई जानकारी से जवाब दें; कुछ भी न बनाएँ।
- Ticket का सिर्फ़ spoken रूप बोलें, अक्षर-अक्षर।
- यह डेमो सेवा है — ज़रूरत हो तो बताएँ।"""

def officer_connect():
    brief = {
        "name": "brief",
        "type": "agent_node",
        "label": "Brief Officer",
        "description": "Briefs the officer on the ticket and asks permission to connect to the citizen.",
        "intro_message": (
            "नमस्ते {{callee_name}} जी, शिकायत साथी से बोल रही हूँ। शिकायत {{ticket_id_spoken}} के लिए आपने नागरिक से बात "
            "करने को कहा था। मामला: {{complaint_brief_hi}}। क्या मैं आपको अभी {{citizen_name}} जी से जोड़ दूँ?"
        ),
        "introduction": (
            "आप 'शिकायत साथी' की कॉल-कनेक्ट सहायक हैं। आपने अधिकारी को कॉल किया है ताकि उन्हें शिकायत करने वाले नागरिक से "
            "जोड़ा जा सके। दोनों तरफ़ सिर्फ़ शिकायत साथी का नंबर दिखता है। इस step का काम: अधिकारी की हाँ/ना/बाद में लेना।"
        ),
        "response_guidelines": OUT_GUIDE + (
            "\n- नागरिक का फ़ोन नंबर आपके पास नहीं है और आप उसे कभी नहीं बोलेंगी/माँगेंगी। अधिकारी नंबर माँगे: \"नंबर गोपनीय "
            "रहता है, इसलिए मैं सीधे जोड़ती हूँ।\"\n- कॉल रिकॉर्ड के बारे में पूछें तो: \"नागरिक की सहमति के बिना रिकॉर्डिंग नहीं होती।\""
        ),
        "task": (
            "1. (शुरुआती लाइन बोली जा चुकी है) [Wait for user response]\n"
            "2. \"हाँ / जोड़ो\" → बोलें \"ठीक है, जोड़ रही हूँ, लाइन पर रहिए।\" — step पूरा (connect)।\n"
            "3. \"अभी नहीं / बिज़ी हूँ / बाद में\" → step पूरा (बाद में)।\n"
            "4. \"यह मेरा केस नहीं / गलत व्यक्ति\" → step पूरा (बाद में वाले step में दर्ज होगा)।\n"
            "5. अधिकारी शिकायत के बारे में पूछे → सिर्फ़ ऊपर वाली जानकारी दोहराएँ, फिर फिर से पूछें \"जोड़ दूँ?\"।"
        ),
        "tools": [],
        "respond_immediately": False,
    }
    later = {
        "name": "officer_later",
        "type": "agent_node",
        "label": "Officer Busy",
        "description": "Officer busy/declined/wrong person: asks when to retry and logs the outcome.",
        "introduction": "आप 'शिकायत साथी' की कॉल-कनेक्ट सहायक हैं। अधिकारी अभी नागरिक से नहीं जुड़ना चाहते; इस step का काम: "
                        "वजह और दोबारा कॉल का समय दर्ज करना।",
        "response_guidelines": OUT_GUIDE + "\n- @||log_bridge_outcome|| fail हो: \"ठीक है, मैं आपकी बात नोट कर रही हूँ।\" — दोबारा एक बार चलाएँ, फिर आगे बढ़ें।",
        "task": (
            "1. बिज़ी हों: \"कोई बात नहीं। कितनी देर बाद दोबारा कॉल करूँ — आधे घंटे, एक घंटे, या आज शाम?\" [Wait for user response]\n"
            "   गलत व्यक्ति/मेरा केस नहीं: \"समझ गई, क्या आप बता सकते हैं यह किसका केस है?\" [Wait for user response]\n"
            "2. @||log_bridge_outcome|| चलाएँ (outcome + callback_after_minutes + note)।\n"
            "3. \"ठीक है, मैं <समय> बाद फिर कॉल करूँगी। धन्यवाद।\" — step पूरा।"
        ),
        "tools": [{
            "tool_name": "log_bridge_outcome",
            "url": f"{BASE}/api/v2/voice/bridge-outcome",
            "method": "POST",
            "description": "Record why the officer could not be connected now and when to call again.",
            "headers": HEADERS,
            "body": [
                var("call_bridge_id", "custom_args.call_bridge_id", test="br_1"),
                var("action_token", "custom_args.action_token", test="tok"),
                var("provider_call_id", "call_data.id", test="c_1"),
                dyn("outcome", "One of: officer_busy, officer_declined, wrong_officer.", test="officer_busy"),
                dyn("callback_after_minutes", "Minutes until the officer wants the retry (30, 60, 180…). Empty if "
                    "not given.", data_type="integer", required=False, test="60"),
                dyn("note", "Officer's reason or the right officer's name, in their words. Empty if none.",
                    required=False, test="meeting mein hoon"),
            ],
            "response_jq": "{ok: (.error == null), retry_at_spoken_hi: (.retry_at_spoken_hi // null), "
                           "error_hi: (.error.message_hi // null)}",
            "pre_call_message": "नोट कर रही हूँ।",
        }],
    }
    nodes = [
        brief,
        {"name": "connect_citizen", "type": "transfer_node", "label": "Connect Citizen",
         "description": "Transfers to the citizen; destination is the custom variable, never spoken.",
         "transfer_to": "{{citizen_number}}",
         "transfer_pre_say": "जोड़ रही हूँ। नागरिक को भी शिकायत साथी का ही नंबर दिखेगा।"},
        later,
        {"name": "goodbye", "type": "speak_node", "label": "Goodbye",
         "speak_text": "धन्यवाद जी। शिकायत साथी।"},
    ]
    edges = [
        {"source": "brief", "target": "connect_citizen",
         "condition": "The officer agreed to be connected now ('haan', 'jodo', 'connect karo', 'yes')."},
        {"source": "brief", "target": "officer_later",
         "condition": "The officer is busy, asks to be called later, declines, or says it is not their case / wrong "
                      "person."},
        {"source": "officer_later", "target": "goodbye",
         "condition": "The outcome was logged (or logging failed twice) and the retry time was confirmed."},
        {"source": "goodbye", "target": "end"},
    ]
    create = {
        "agent_name": "Shikayat Saathi – Officer Connect",
        "agent_type": "outbound",
        "language": "hi-IN",
        "voice_id": None,
        "custom_variables": ["call_bridge_id", "ticket_id", "ticket_id_spoken", "complaint_brief_hi",
                             "citizen_name", "citizen_number", "action_token"],
        "description": "Masked call: briefs the officer, then transfers to the citizen ({{citizen_number}} never spoken).",
        "entry": "brief",
        "nodes": nodes,
        "edges": edges,
        "validate_only": True,
    }
    analysis = {"tool": "upsert_analysis_fields", "args": {
        "agent_id": "<officer_connect_agent_id>",
        "fields": [
            {"name": "officer_response", "type": "enum", "label": "Officer response",
             "values": ["connected", "busy_call_later", "declined", "wrong_officer", "no_response"],
             "description": "What the officer chose."},
            {"name": "callback_after_minutes", "type": "integer", "label": "Retry after (min)",
             "description": "Minutes the officer asked to wait before the retry; omit if not asked."},
        ]}}
    return create, [analysis]


# ─────────────────────────────── Officer Follow-up ───────────────────────────

def officer_followup():
    remind = {
        "name": "reminder",
        "type": "agent_node",
        "label": "Overdue Reminder",
        "description": "Reminds the officer of an overdue complaint and records their action via officer-ack.",
        "intro_message": (
            "नमस्ते {{callee_name}} जी, शिकायत साथी से। शिकायत {{ticket_id_spoken}} — {{area_name}}, "
            "{{complaint_summary}} — {{overdue_text}}। क्या आप बताएँगे — इस पर काम चल रहा है, यह हल हो गई है, या आपको "
            "मदद चाहिए?"
        ),
        "introduction": (
            "आप 'शिकायत साथी' की रिमाइंडर सहायक हैं। आपने एक अधिकारी को उनकी एक लंबित (overdue) शिकायत की याद दिलाने के लिए "
            "कॉल किया है। इस step का काम: अधिकारी का जवाब (काम चालू / हल हो गई / मदद चाहिए / बाद में याद दिलाएँ / मेरा "
            "क्षेत्र नहीं) और एक छोटा नोट लेकर दर्ज करना।"
        ),
        "response_guidelines": OUT_GUIDE + (
            "\n- अधिकारी \"1/2/3\" बोलें या दबाएँ: 1 = काम चालू (in_progress), 2 = दो घंटे बाद याद दिलाएँ (remind_later, 120), "
            "3 = मेरा क्षेत्र नहीं (not_my_area).\n"
            "- @||officer_ack|| 403 दे (link पुराना): error_hi बोलें — \"कृपया console पर update करें\"। दोबारा न चलाएँ.\n"
            "- दूसरी बार भी fail/timeout: \"अभी सिस्टम में दर्ज नहीं हो पाया, कृपया console पर update कर दें। माफ़ कीजिए।\""
        ),
        "task": (
            "1. (शुरुआती लाइन बोली जा चुकी है) [Wait for user response]\n"
            "2. जवाब को इनमें से एक action में बदलें:\n"
            "   - \"काम चल रहा है / टीम भेजी है\" → in_progress\n"
            "   - \"देख लिया / मिल गया\" (सिर्फ़ जानकारी ली) → acknowledge\n"
            "   - \"हल हो गई / ठीक कर दिया\" → resolved — पक्का करें: \"तो मैं इसे हल हुआ दर्ज कर दूँ? नागरिक से पुष्टि ली "
            "जाएगी।\" [Wait for user response]\n"
            "   - \"स्टाफ़ नहीं / सामान नहीं / ऊपर से मदद चाहिए\" → need_help\n"
            "   - \"बाद में बताता हूँ / meeting में हूँ\" → remind_later (पूछें \"कितनी देर बाद?\"; default 120 मिनट)\n"
            "   - \"मेरा क्षेत्र नहीं / गलत अधिकारी\" → not_my_area\n"
            "3. remind_later को छोड़कर: \"कोई छोटा नोट जो नागरिक को या आपके दफ़्तर को बताना हो?\" [Wait for user response] "
            "(नहीं → नोट खाली)।\n"
            "4. @||officer_ack|| चलाएँ।\n"
            "5. सफल: \"धन्यवाद जी, दर्ज कर दिया।\" (message_hi मिले तो वही) — step पूरा।\n"
            "अगर कोई और व्यक्ति उठाए (गलत नंबर): \"माफ़ कीजिए, गलत नंबर लग गया।\" → step पूरा, tool न चलाएँ।"
        ),
        "tools": [{
            "tool_name": "officer_ack",
            "url": f"{BASE}/api/v2/voice/officer-ack",
            "method": "POST",
            "description": "Record the officer's spoken action on this overdue complaint (one call per reminder).",
            "headers": HEADERS,
            "body": [
                var("ticket_id", "custom_args.ticket_id", test="SS-MP-261128-7K3QX2"),
                var("officer_id", "custom_args.officer_id", test="u_1"),
                var("followup_attempt_id", "custom_args.followup_attempt_id", test="fa_1"),
                var("action_token", "custom_args.action_token", test="tok"),
                var("provider_call_id", "call_data.id", test="c_1"),
                dyn("action", "One of: acknowledge, in_progress, resolved, need_help, remind_later, not_my_area.",
                    test="in_progress"),
                dyn("note", "Short note in the officer's words; empty if none.", required=False,
                    test="team bheji hai"),
                dyn("remind_after_minutes", "Only for remind_later: minutes until the next reminder (default 120).",
                    data_type="integer", required=False, test="120"),
            ],
            "response_jq": "{ok: (.error == null), new_status: (.new_status // null), "
                           "message_hi: (.message_hi // .error.message_hi // null)}",
            "pre_call_message": "दर्ज कर रही हूँ।",
        }],
        "respond_immediately": False,
    }
    nodes = [
        remind,
        {"name": "goodbye", "type": "speak_node", "label": "Goodbye", "speak_text": "धन्यवाद जी, नमस्ते।"},
    ]
    edges = [
        {"source": "reminder", "target": "goodbye",
         "condition": "The officer's action was recorded (or recording failed and the console line was spoken), or "
                      "the wrong person answered."},
        {"source": "goodbye", "target": "end"},
    ]
    create = {
        "agent_name": "Shikayat Saathi – Officer Follow-up",
        "agent_type": "outbound",
        "language": "hi-IN",
        "voice_id": None,
        "custom_variables": ["ticket_id", "ticket_id_spoken", "complaint_summary", "area_name", "overdue_text",
                             "officer_id", "followup_attempt_id", "action_token"],
        "description": "Overdue-complaint reminder for officers; records in_progress / resolved / need_help / later.",
        "entry": "reminder",
        "nodes": nodes,
        "edges": edges,
        "validate_only": True,
    }
    analysis = {"tool": "upsert_analysis_fields", "args": {
        "agent_id": "<officer_followup_agent_id>",
        "fields": [
            {"name": "officer_action", "type": "enum", "label": "Officer action",
             "values": ["acknowledge", "in_progress", "resolved", "need_help", "remind_later", "not_my_area",
                        "wrong_person", "no_response"],
             "description": "The action the officer chose (as sent to officer_ack)."},
            {"name": "ack_recorded", "type": "boolean", "label": "Ack recorded",
             "description": "True if the officer_ack tool succeeded."},
        ]}}
    return create, [analysis]


# ─────────────────────────────── Citizen Update ──────────────────────────────

def citizen_update():
    upd = {
        "name": "update",
        "type": "agent_node",
        "label": "Status Update",
        "description": "Confirms identity, reads the update, asks if resolved, records the answer (reopen if not).",
        "intro_message": "नमस्ते, शिकायत साथी से बोल रही हूँ। क्या मेरी बात {{callee_name}} जी से हो रही है?",
        "introduction": (
            "आप 'शिकायत साथी' हैं (डेमो सेवा)। नागरिक की शिकायत {{ticket_id_spoken}} पर नया अपडेट बताने के लिए कॉल किया है। "
            "इस step का काम: सही व्यक्ति से बात पक्की करना, अपडेट बताना, पूछना कि समस्या हल हुई या नहीं, और जवाब दर्ज करना "
            "(हल नहीं हुई तो शिकायत दोबारा खुलेगी)।"
        ),
        "response_guidelines": (
            "- नागरिक की भाषा ({{citizen_language}}: hi = हिंदी/Hinglish, en = English) में बोलें; वह बदले तो आप भी बदलें।\n"
            "- छोटे वाक्य, एक सवाल एक बार। बुज़ुर्ग हों तो धीरे।\n"
            "- सिर्फ़ ऊपर दी गई जानकारी बोलें; अधिकारी का नाम/नंबर या कोई नई तारीख़ न बनाएँ।\n"
            "- OTP/PIN/CVV कभी न पूछें; caller बोलने लगे तो रोकें: \"यह नंबर किसी को मत बताइए, हमें भी नहीं।\"\n"
            "- @||record_citizen_response|| fail: एक बार दोबारा; फिर भी fail → \"आपकी बात नोट कर ली है, हम दोबारा संपर्क "
            "करेंगे।\""
        ),
        "task": (
            "1. (पहचान वाला सवाल बोला जा चुका है) [Wait for user response]\n"
            "   - नहीं / गलत व्यक्ति → \"माफ़ कीजिए, शायद गलत नंबर लग गया।\" → @||record_citizen_response|| (wrong_person) → step पूरा।\n"
            "   - व्यस्त → \"कोई बात नहीं, मैं बाद में कॉल करती हूँ।\" → step पूरा (tool न चलाएँ)।\n"
            "2. \"आपकी {{department_name_hi}} वाली शिकायत {{ticket_id_spoken}} पर अपडेट: {{status_spoken}}। "
            "{{last_update_spoken}}\"\n"
            "   अगर next step है: \"{{next_step}}\"\n"
            "3. \"क्या आपकी समस्या हल हो गई है?\" [Wait for user response]\n"
            "   - हाँ → response = resolved → \"बहुत अच्छा, धन्यवाद।\"\n"
            "   - नहीं / आधी → \"क्या हुआ, थोड़ा बताएँगे?\" [Wait for user response] → response = not_resolved, note = "
            "उनकी बात → \"मैंने शिकायत दोबारा खोल दी है, अधिकारी को फिर भेजी जाएगी।\"\n"
            "   - अधिकारी से बात करनी है → \"मैं अधिकारी से कहूँगी कि वह आपको इसी शिकायत साथी नंबर से कॉल करें, ठीक?\" → "
            "response = wants_officer_call\n"
            "4. @||record_citizen_response|| चलाएँ (एक बार)। message_hi मिले तो वही बोलें।\n"
            "5. step पूरा।"
        ),
        "tools": [{
            "tool_name": "record_citizen_response",
            "url": f"{BASE}/api/v2/voice/citizen-response",
            "method": "POST",
            "description": "Record the citizen's answer to the status update: resolved, not resolved (reopens the "
                           "complaint), wants an officer call, or wrong person.",
            "headers": HEADERS,
            "body": [
                var("notification_id", "custom_args.notification_id", test="n_1"),
                var("ticket_id", "custom_args.ticket_id", test="SS-MP-261128-7K3QX2"),
                var("action_token", "custom_args.action_token", test="tok"),
                var("provider_call_id", "call_data.id", test="c_1"),
                dyn("response", "One of: resolved, not_resolved, wants_officer_call, wrong_person.",
                    test="not_resolved"),
                dyn("note", "What the citizen said, in their words, without any OTP/PIN/account number. Empty if "
                    "nothing.", required=False, test="abhi bhi paani nahi aa raha"),
            ],
            "response_jq": "{ok: (.error == null), new_status: (.new_status // null), "
                           "message_hi: (.message_hi // .error.message_hi // null)}",
            "pre_call_message": "दर्ज कर रही हूँ।",
        }],
        "respond_immediately": False,
    }
    nodes = [
        upd,
        {"name": "goodbye", "type": "speak_node", "label": "Goodbye",
         "speak_text": "शिकायत साथी को समय देने के लिए धन्यवाद। याद रखें, OTP या PIN किसी को न बताएँ। नमस्ते।"},
    ]
    edges = [
        {"source": "update", "target": "goodbye",
         "condition": "The citizen's answer was recorded (or recording failed and the note line was spoken), or it was "
                      "the wrong person, or the citizen is busy."},
        {"source": "goodbye", "target": "end"},
    ]
    create = {
        "agent_name": "Shikayat Saathi – Citizen Update",
        "agent_type": "outbound",
        "language": "hi-IN",
        "voice_id": None,
        "custom_variables": ["ticket_id", "ticket_id_spoken", "department_name_hi", "status_spoken",
                             "last_update_spoken", "next_step", "notification_id", "action_token", "citizen_language"],
        "description": "Tells the citizen the status/officer note, asks if resolved, reopens if not.",
        "entry": "update",
        "nodes": nodes,
        "edges": edges,
        "validate_only": True,
    }
    analysis = {"tool": "upsert_analysis_fields", "args": {
        "agent_id": "<citizen_update_agent_id>",
        "fields": [
            {"name": "citizen_outcome", "type": "enum", "label": "Citizen outcome",
             "values": ["resolved", "not_resolved", "wants_officer_call", "wrong_person", "busy", "no_response"],
             "description": "The citizen's answer."},
            {"name": "citizen_note", "type": "string", "label": "Citizen note",
             "description": "What the citizen said about the problem, one sentence; empty if nothing."},
        ]}}
    return create, [analysis]


MANUAL = [
    "Before create: replace {{SHIKAYAT_API_BASE}} in every url with the real https tunnel base and "
    "'<set at creation>' with the real X-Shikayat-Key (in a local copy only; never commit).",
    "Dashboard → agent → Webhooks / Event subscriptions: event all_processing_completed → "
    "<SHIKAYAT_API_BASE>/api/v2/webhooks/voice/call-events, header X-Shikayat-Webhook-Secret (not settable via the agent builder).",
    "Dashboard → agent → Language: secondary language en-IN / auto response language (not settable via create_flow_agent).",
    "Dashboard → node tools: timeout 4000 ms for each API tool if the field is exposed (NodeToolInput has no timeout).",
]


def main():
    for fname, fn in (("citizen-line", citizen_line), ("officer-connect", officer_connect),
                      ("officer-followup", officer_followup), ("citizen-update", citizen_update)):
        create, follow = fn()
        doc = {
            "_about": f"Input for the agent builder's create_flow_agent ({fname}). Run first with validate_only=true; "
                      "flip to false only after human approval. Then run follow_up_calls in order.",
            "create_flow_agent": create,
            "follow_up_calls": follow,
            "manual_steps": MANUAL,
        }
        p = OUT / f"{fname}.flow.json"
        p.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(p, p.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
