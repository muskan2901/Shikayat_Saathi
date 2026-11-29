# 04 — Departments, routing and intake

Design spec for the router node and the seven department nodes of the Shikayat Saathi voice agent.
Prototype: every complaint is **simulated**. Nothing is sent to a real department, and the agent says so
on the call and in the SMS.

Research date: 28 Nov 2026. Facts marked **(unverified)** came from secondary sites or were not found
on an official page. Check them before any real-world use.

Codes: `municipal`, `electricity`, `water`, `cyber_fraud`, `banking`, `consumer`, `general`.
The current app (`backend/app/domain.py`) has only the first four plus `cyber_fraud`. `water`, `banking`
and `general` are new. Today water supply is a `municipal` subcategory (`water_supply`). It moves to `water`.

---

## 0. Rules for every department node

- **One question per turn.** Fill a field from the first story when the caller already said it. Never ask again for something already given.
- **Ask required fields only.** Ask optional fields once, and accept "pata nahi" (don't know) → `skipped`.
- **Never ask, and stop the caller if they start:** OTP, UPI PIN, ATM PIN, CVV, card expiry, full card or account number, net-banking password, full Aadhaar number. If the caller says any of these, redact it (`safety.redact_sensitive`) and say: "यह नंबर किसी को मत बताइए, हमें भी नहीं। हमें इसकी ज़रूरत नहीं है।" ("Don't tell anyone this number, not even us. We don't need it.") A bank account or card is referred to by its **last 4 digits** only.
- **Before anything else**, run the safety check on each turn (section 3).
- **Disclaimer.** Say it once at the start ("यह एक प्रोटोटाइप है, शिकायत असली विभाग को नहीं जाती" — "this is a prototype, the complaint does not go to the real department"), again at filing, and in the SMS.

---

## 1. Department tables

### 1.1 `municipal` — urban local body (Nagar Nigam / Nagar Palika); in villages, the Gram Panchayat

| Item | Spec |
|---|---|
| Subcategories | `streetlight`, `garbage`, `waterlogging`, `drainage` (sewer, open manhole), `road` (potholes), `stray_animals`, `encroachment`, `public_toilet` |
| Authority | Urban: the city's municipal corporation or council. In Indore that is Indore Municipal Corporation (311 app; numbers in circulation 1800-233-5522 and 1800-233-1311 **(unverified)**). Rural: Gram Panchayat / Janpad. State fallback: the state grievance portal (MP: CM Helpline **181**, a state-government channel) or CPGRAMS. |
| SLA | Municipal SLAs vary by ULB charter **(unverified)**. MP CM Helpline says resolution "may vary from 7 days to 30 days" by complaint type (cmhelpline.mp.gov.in FAQ). CPGRAMS: 21 days, appeal decided in 30 days (DARPG OM 23.08.2024). |
| Ladder | L1 ward/zone office → L2 Municipal Commissioner (via 311 or CM Helpline auto-escalation, MP levels L1–L4) → L3 state portal / CPGRAMS appeal |
| Required | `issue_type` — "किस चीज़ की दिक्कत है — लाइट, कचरा, नाली, सड़क, या कुछ और?" · `location` — see section 6 · `duration` — "यह कब से है?" |
| Optional | `landmark`, `ward` ("वार्ड नंबर पता हो तो बताइए"), `photo_later` (by SMS link) |
| Urgency | Open manhole, waterlogging with live wire, or a fallen tree on a road → **critical** + "उस जगह से दूर रहें, बच्चों को दूर रखें, ज़रूरत हो तो 112 पर कॉल करें". Sewage in a public area near a school → high. |

### 1.2 `electricity` — state DISCOM (state-specific)

| Item | Spec |
|---|---|
| Subcategories | `outage`, `billing`, `meter`, `voltage`, `hazard`, `connection`, `disconnection_reconnection` |
| Authority | The state's distribution company. Western MP / Indore: MP Paschim Kshetra Vidyut Vitaran Co. (MPPKVVCL). National electricity complaint number **1912** (listed by aggregators for MPPKVVCL, **unverified on an official page**). Rule 14 of the Electricity (Rights of Consumers) Rules 2020 makes a 24x7 toll-free call centre mandatory. Map DISCOM by state + district (a config table, not hard-coded). |
| SLA (central rules, gazette text) | New connection ≤ 7 days metro / 15 days other municipal / 30 days rural (Rule 4) · meter testing ≤ 30 days of complaint · replacing a defective, burnt or stolen meter ≤ 24 h urban / 72 h rural (Rule 5(13)(c)) · missing first bill issued ≤ 7 days after the consumer complains · reconnection ≤ 6 working hours after dues are paid · CGRF decides "normally 30 days, in any case not exceeding 45 days" (Rule 15(2)). Supply-restoration hours are set by each SERC's Standards of Performance. Examples: Punjab, fuse-off 4 h urban / 8 h rural; Odisha, 6 h towns / 24 h rural. **MPERC figure unverified.** |
| Ladder | L1 call centre / sub-division (complaint no.) → L2 CGRF (sub-division → division → circle → company level) → L3 Electricity Ombudsman appointed by the SERC (Rule 15(3)) |
| Required | `issue_type` · `location` · `duration` (if not billing) — "बिजली कब से गई है?" · `billing_period` (if billing) — "किस महीने का बिल गलत है?" |
| Optional | `consumer_number` — "बिल पर जो उपभोक्ता क्रमांक / IVRS नंबर छपा है, वो बताइए". Accept as printed: 6–16 alphanumerics, no fixed format, and never reject it. · `bill_amount` · `area_affected` ("पूरी गली या सिर्फ आपका घर?") |
| Urgency | Live/fallen wire, sparking transformer or pole, shock from a pole, meter or tap → **critical**: "तार से कम से कम 10 कदम दूर रहें, उसे मत छुएँ, बच्चों और जानवरों को दूर रखें। अभी 1912 पर बिजली विभाग को और खतरा हो तो 112 पर बताएँ।" Someone has received a shock → 108/112 first, then the ticket. |

### 1.3 `water` — urban water utility / ULB, rural PHED / Gram Panchayat

| Item | Spec |
|---|---|
| Subcategories | `no_supply`, `low_pressure`, `contaminated` (dirty, smelly or sewage-mixed), `pipeline_leak`, `new_connection`, `water_bill`, `tanker` |
| Authority | Urban: the city's water body. Delhi: Delhi Jal Board (24x7 **1916**, DJB). Indore: Indore Municipal Corporation (Narmada supply, 311 app). Others: the ULB's water works. Rural: Gram Panchayat / VWSC, state PHED. The Jal Jeevan Mission grievance portal is jalsamadhan.in, phone 1800-121-2164 **(unverified on a ministry page)**. |
| SLA | Utility charters vary **(unverified)**. Fallback: state portal (MP 7–30 days) or CPGRAMS (21 days). |
| Ladder | L1 zone/ward water office → L2 utility head (DJB CEO / Municipal Commissioner / PHED EE) → L3 state portal / CPGRAMS |
| Required | `issue_type` — "पानी आ नहीं रहा, कम आ रहा है, या गंदा आ रहा है?" · `location` · `duration` |
| Optional | `supply_source` (नल/नर्मदा लाइन/बोरिंग/टैंकर — tap, Narmada line, borewell, tanker) · `households_affected` · `consumer_number` (as printed on the water bill) |
| Urgency | `contaminated` with sewage, smell or colour → **critical** + "यह पानी पीने या खाना बनाने में मत लें; उबालकर ही पीएँ। उल्टी-दस्त हो तो 108 या नज़दीकी अस्पताल।" Reason: Indore's Bhagirathpura outbreak (Dec 2025–Jan 2026) came from sewage entering a municipal pipeline, with multiple deaths reported. More than 3 households sick → critical. No water > 48 h → high. |

### 1.4 `cyber_fraud` — I4C (MHA) + state cyber cell

| Item | Spec |
|---|---|
| Subcategories | `upi_fraud`, `otp_fraud`, `card_fraud`, `phishing`, `investment_scam`, `online_shopping_fraud`, `loan_app_fraud`, `sextortion_threat` |
| Authority | National Cyber Crime Helpline **1930** and cybercrime.gov.in (I4C). Money that has gone is frozen through CFCFRMS. Attempted fraud with no money lost → Sanchar Saathi **Chakshu** (sancharsaathi.gov.in/sfc). After that, the district cyber cell / police station. Also tell the caller's own bank (see `banking`). |
| SLA | No statutory SLA. Speed is everything: report "within the golden hour", and success drops sharply after the first few hours (exact figures differ by source, **unverified**). RBI: reporting to the bank within 3 working days → zero liability for a third-party breach. The bank must shadow-credit within 10 working days and resolve within 90 days (RBI circular, 6 Jul 2017). |
| Ladder | L1 1930 / cybercrime.gov.in acknowledgement → L2 district cyber cell / FIR → L3 state cyber HQ; in parallel the bank → RBI Ombudsman |
| Flow | **Before intake**, if money is gone: "सबसे पहले अभी 1930 पर कॉल करें — पहले घंटे सबसे ज़रूरी हैं। और अपने बैंक को फ़ोन करके कार्ड/UPI बंद करवाएँ। मैं आपकी जानकारी लिख लेती हूँ ताकि आप वहाँ बता सकें।" Offer to end the call so they can dial 1930 at once, and to call back. |
| Required | `fraud_type` · `amount` — "कितने पैसे कटे?" · `incident_at` — "यह कब हुआ — आज, कल?" · `city` |
| Optional | `transaction_ref` (UTR, 12 digits for UPI) · `bank_name` · `account_last4` · `fraudster_number` · `reported_1930` (yes/no) |
| Urgency | Money lost ≤ 24 h ago (or time unknown) → **high** + the 1930 script first. Threat, blackmail, sextortion → also 112; if a woman or a child is involved → women helpline / 1098. Never ask for the OTP "to check". |

### 1.5 `banking` — the bank's grievance cell → RBI Integrated Ombudsman

| Item | Spec |
|---|---|
| Subcategories | `failed_txn_not_reversed` (ATM/UPI debit without cash), `unauthorised_debit`, `charges_dispute`, `loan_emi_recovery_harassment`, `account_kyc_freeze`, `pension_deposit`, `card_issue`, `poor_service` |
| Authority | L1: the bank's branch / grievance cell (Principal Nodal Officer). L2: **RBI Ombudsman** via cms.rbi.org.in, toll-free **14448** (IVRS 24x7; agents 8 am–10 pm Mon–Sat, Hindi + 10 languages). Filing is free. RB-IOS **2026**, in force since 1 Jul 2026, replaced RB-IOS 2021. |
| SLA | Bank has **30 days** (or a longer RBI/NPCI/card-network TAT, whichever is higher). The caller then has **90 days** to file with the Ombudsman (from the TAT expiry or the bank's last reply, whichever is later). The Ombudsman can award up to ₹3 lakh for time, expenses and mental anguish. Appeal to the Appellate Authority within 30 days of the award. Unauthorised e-transactions: see `cyber_fraud`. |
| Ladder | L1 bank complaint (get a complaint no.) → L2 RBI Ombudsman (CMS) after 30 days or an unsatisfactory reply → L3 Appellate Authority (RBI) |
| Required | `issue_type` · `bank_name` — "किस बैंक का खाता है?" · `incident_date` · `complained_to_bank` — "क्या आपने बैंक में शिकायत की है? कब?" |
| Optional | `bank_complaint_no` · `amount` · `branch_city` · `account_last4` ("सिर्फ आखिरी चार अंक") |
| Urgency | Unauthorised debit → reroute to `cyber_fraud` (1930 + block now). Recovery agent threatening violence → 112. If `complained_to_bank = no` → file the ticket and tell the caller to complain to the bank first; the Ombudsman date = bank date + 30 days. |

### 1.6 `consumer` — National Consumer Helpline → Consumer Commission

| Item | Spec |
|---|---|
| Subcategories | `defective`, `refund`, `delivery`, `overcharging` (above MRP), `warranty`, `service`, `ecommerce`, `telecom_dth` |
| Authority | **NCH 1915** / 1800-11-4000, WhatsApp 8800001915, consumerhelpline.gov.in (Dept. of Consumer Affairs). The docket goes to "convergence" partner companies, of which there are 1,000+. Then the District Consumer Commission (e-Daakhil). Pecuniary limits: District up to ₹50 lakh, State ₹50 lakh–₹2 crore, National > ₹2 crore (2021 Rules). |
| SLA | NCH has no statutory SLA **(unverified)**. Limitation for a Commission complaint: 2 years from the cause of action (CPA 2019 s.69, **not re-checked online**). |
| Ladder | L1 company's customer care (complaint no.) → L2 NCH 1915 docket → L3 District Consumer Commission |
| Required | `product` · `company` · `problem` · `resolution` ("आप क्या चाहते हैं — पैसे वापस, बदलना, या ठीक करवाना?" — "What do you want: your money back, a replacement, or a repair?") · `city` |
| Optional | `purchase_date`, `amount`, `order_or_bill_no` |
| Urgency | Low by default. Unsafe product (gas cylinder leak, sparking appliance) → safety line first (LPG: 1906 **(unverified)**; else 112). |

### 1.7 `general` — anything else, routed to the state portal / CPGRAMS

| Item | Spec |
|---|---|
| Subcategories | `ration_pds`, `pension_scheme`, `certificate_delay`, `police_non_registration`, `health_facility`, `education`, `other` |
| Authority | State-government matters: the state portal (MP: CM Helpline 181 / cmhelpline.mp.gov.in). Central ministries: **CPGRAMS** pgportal.gov.in. |
| SLA | CPGRAMS 21 days (interim ATR if longer), appeal 30 days. MP CM Helpline 7–30 days by type. MP L1–L4 day limits differ per department (e.g. AYUSH: L1 7/15, L2 7, L3 14 working days), so **no single statewide table was found (unverified)**. |
| Ladder | L1 department officer → L2 Nodal Appellate Authority / higher level (CM Helpline L2–L4) → L3 CMO / DARPG |
| Required | `summary` (caller's words, 1–2 sentences) · `department_guess` · `location` |
| Optional | `previous_complaint_no` |
| Urgency | Any danger to life, violence or medical emergency → section 3. |

---

## 2. Escalation timing (callback + draft)

| Dept | Callback check | Escalation draft prepared when |
|---|---|---|
| electricity outage/hazard | +4 h urban / +24 h rural | supply not back by the SERC limit (default 24 h, **unverified for MP**) |
| electricity billing/meter | +7 days | meter not replaced in 72 h; no reply in 30 days → CGRF; CGRF > 45 days → Ombudsman |
| municipal, water | +3 days | +7 days unresolved (state portal); +21 days → CPGRAMS-style appeal |
| water contaminated | +24 h | +48 h |
| cyber_fraud | +2 h | +3 days without FIR / acknowledgement |
| banking | +15 days | bank day 30 → Ombudsman draft, filed before day 30+90 |
| consumer | +7 days | +15 days → NCH docket; +30 days → Commission draft |
| general | +7 days | +21 days |

---

## 3. Safety and urgency (run on every turn, before routing)

| Trigger (any language) | Priority | Say immediately |
|---|---|---|
| Live/fallen wire, sparking transformer, shock, open manhole | critical | stay away + 1912 / ULB + 112 |
| Fire, injury, someone unconscious, accident | critical | "अभी 112 पर कॉल करें"; ambulance 108 |
| Sewage in drinking water, many people sick | critical | don't drink; 108 for illness |
| Money lost to fraud, ≤ 24 h or time unknown | high | 1930 now + block card/UPI via the bank |
| Threat, violence, blackmail | critical | 112 |
| Woman in distress | critical | 112; women helpline is **state-specific**: 181 in many states, but in **MP, 181 is the CM Helpline**. MP women helpline 1090 (news report, **unverified on an official page**). Use 112 as the safe default. |
| Child at risk | critical | 1098 (Childline, **not re-verified**) or 112 |

112 is the unified ERSS number. MHA says 100/101/108/181 are being folded into it. The agent never delays this advice to collect fields.

---

## 4. Router node

### 4.1 Utterances

| Dept | Examples |
|---|---|
| municipal | "हमारी गली की लाइट 10 दिन से बंद है" · "kachra gaadi teen din se nahi aayi" · "road pe bada gaddha hai, scooty gir gayi" · "nali chok hai, ganda paani sadak pe" · "There's an open manhole near the school" · "baarish mein poora mohalla bhar jaata hai" |
| electricity | "सुबह से लाइट नहीं है" · "is mahine ka bijli bill 4000 aa gaya" · "meter tez bhaag raha hai" · "khambe pe chingari nikal rahi hai" · "voltage kam hai, pankha dheere chalta hai" · "New connection applied a month ago, nothing" |
| water | "नल में दो दिन से पानी नहीं आया" · "narmada ka paani ganda aur badboo wala aa raha" · "pressure itna kam ki tanki nahi bharti" · "pipeline phooti hai, paani beh raha" · "Water bill is wrong" · "paani mein keede aa rahe" |
| cyber_fraud | "किसी ने KYC बोलकर OTP लिया, 20,000 कट गए" · "UPI pe collect request accept kiya, paise chale gaye" · "Telegram task scam mein 50k gaye" · "loan app wale photo viral karne ki dhamki de rahe" · "Got a fake electricity disconnection SMS and paid" |
| banking | "ATM से पैसे नहीं निकले पर खाते से कट गए" · "bank ne bina bataye charges kaate" · "branch wale passbook update nahi kar rahe" · "recovery agent ghar aake gaali deta hai" · "My account is frozen for KYC" |
| consumer | "नया फ़ोन 10 दिन में खराब, दुकानदार बदल नहीं रहा" · "online order aaya hi nahi, refund nahi mila" · "MRP se zyada paise liye" · "warranty mein fridge theek nahi kar rahe" · "DTH recharge kiya, channel band" |
| general | "राशन दुकान वाला गेहूँ कम देता है" · "vridha pension 4 mahine se nahi aayi" · "jaati praman patra nahi ban raha" · "thane wale report nahi likh rahe" · "Hospital mein doctor nahi baithte" |

**Sunita (multi-problem):** "बेटा, तीन दिन से नल में पानी नहीं, ऊपर से बिजली का बिल दुगना आया, और कल किसी ने फ़ोन पे OTP पूछ के 5000 निकाल लिए।" Router output: `[cyber_fraud(high), water, electricity/billing]`.

### 4.2 Disambiguation rules (ask one short question, then route)

| Ambiguous word | Question | Route |
|---|---|---|
| "paani" (water) | "नल का पानी नहीं आ रहा, या सड़क/घर में पानी भर रहा है?" | tap/supply/dirty → `water`; collected/flooding → `municipal/waterlogging` |
| "bill" | "बिजली का बिल या पानी का बिल?" | `electricity/billing` / `water/water_bill`; mobile/DTH bill → `consumer` |
| "light" | "घर की बिजली या गली की खंभे वाली लाइट?" | home → `electricity/outage`; street → `municipal/streetlight` |
| "paise kat gaye" (money got deducted) | "क्या आपने किसी को OTP/PIN बताया या कोई लिंक दबाया था?" | yes / unknown caller → `cyber_fraud`; ATM/failed UPI/bank charges → `banking` |
| "nali / gutter" (drain) | "पीने के पानी में गंदा पानी मिल रहा है क्या?" | yes → `water/contaminated` (critical); no → `municipal/drainage` |
| "taar" (wire) | (no question, safety first) | `electricity/hazard` critical |
| "dukan / company" (shop / company) | "सरकारी विभाग या कोई दुकान/कंपनी?" | company → `consumer`; else `general` |

Confidence rule: route when one label clearly beats the rest (≥ 0.75, threshold to be tuned). Otherwise ask up to 2 disambiguation questions, then `general`. The caller can always say "nahi, ye bijli ka hai", and the router re-routes while keeping location fields (`EQUIVALENT_FIELDS`).

---

## 5. Multi-complaint flow

1. Router extracts every problem → queue, ordered by priority (critical → high → rest, then the order spoken).
2. Confirm the list: "आपकी तीन शिकायतें हैं — (1) पैसे कटना, (2) पानी, (3) बिजली बिल। पहले पैसों वाली लेते हैं क्योंकि उसमें जल्दी ज़रूरी है, ठीक?"
3. Hand off to department node 1 → file → ticket 1. Return to the router with the queue.
4. **Shared fields carry over** (name, city, mohalla, landmark). Confirm them, don't re-ask: "पता वही — पलासिया, इंदौर?"
5. Separate ticket, SMS, SLA and callback for each. At the end, read back all ticket ids in one line.
6. If the caller drops mid-queue, the filed tickets stand and the rest are noted as `pending_intake` on the callback.
7. One problem with two departments (sewage in tap water caused by a drain) → one ticket in the primary department (`water`), with the secondary department noted in the escalation draft.

---

## 6. Geography capture by voice

Ask in this order, one per turn:

1. "आप किस शहर या गाँव से बोल रही हैं?" → city/village.
2. "मोहल्ला या कॉलोनी का नाम?" → area.
3. "पास में कोई पहचान की जगह — मंदिर, स्कूल, चौराहा?" → landmark (needed for municipal, water and electricity hazards).
4. Confirm the district: "यह इंदौर ज़िले में है, सही?". Resolve the name against the LGD village/town directory **(source not checked in this pass)** to state + district + urban/rural. Urban/rural picks the ULB vs Gram Panchayat and the SLA column.
5. Optional: "पिन कोड पता है?". Six digits; use to cross-check the district.

- The caller-number telecom circle (e.g. "MP & CG") is a **hint only**. People call from migrant numbers.
- Same-sounding places (Indore vs Indora, Mhow = Dr. Ambedkar Nagar) → confirm the district every time.
- Malwi/Hindi number words ("साढ़े तीन सौ", three and a half hundred = 350) are normalised before validation.

---

## 7. Scripts

### 7.1 Read-back and confirm (department node)

> "मैं पढ़कर सुनाती हूँ, गलत हो तो बताइए। शिकायत: **पानी — नल में पानी नहीं आ रहा**, जगह: **पलासिया, इंदौर, गीता भवन के पास**, कब से: **तीन दिन**। क्या यह सही है?"
> ("Let me read it back; tell me if anything is wrong. Complaint: water, no water in the tap. Place: Palasia, Indore, near Geeta Bhawan. Since: three days. Is this right?")

- "हाँ" (yes) → file. "नहीं" (no) → "क्या बदलना है — जगह, समय या शिकायत?" ("What should I change: the place, the time, or the complaint?") → `ASK_WHICH_FIELD`.
- After filing: "आपकी शिकायत नंबर **SS-WTR-4821** दर्ज हुई। यह प्रोटोटाइप है, इसलिए असली विभाग को नहीं भेजी गई। असली में यह **इंदौर नगर निगम, जलकार्य विभाग** को जाती। आमतौर पर ७ दिन में हल होना चाहिए; मैं ३ दिन बाद फ़ोन करके पूछूँगी। SMS भेज रही हूँ।"
  ("Your complaint number SS-WTR-4821 is registered. This is a prototype, so it was not sent to the real department. In reality it would go to Indore Municipal Corporation, Water Works Department. It should usually be resolved in 7 days; I'll call in 3 days to check. I'm sending an SMS.")
- Ticket id: `SS-<DEPT3>-<4 digits>`, spoken digit by digit ("चार आठ दो एक", "four eight two one"). Dept codes: MUN ELE WTR CYB BNK CNS GEN.

### 7.2 SMS templates

Devanagari SMS use UCS-2, which allows **70 chars per segment (67 when split)**. Only GSM-7 (Latin) gets 160. So for basic phones, send the Hindi version as 2–3 segments **and** offer a 160-char Hinglish (Latin script) version.

**Hinglish, GSM-7 (≈150 chars):**
```
Shikayat Saathi DEMO: SS-WTR-4821 Pani, Palasia Indore. Office: Indore Nagar Nigam Jalkarya. 3 din me call karenge. Asli vibhag ko nahi bheji gayi.
```

**Hindi, UCS-2 (3 segments × ≤ 67):**
```
शिकायत साथी (डेमो): नं. SS-WTR-4821, पानी, पलासिया इंदौर।
कार्यालय: इंदौर नगर निगम जलकार्य। 3 दिन में कॉल करेंगे।
यह प्रोटोटाइप है, असली विभाग को नहीं भेजी गई।
```

**English (≈155 chars):**
```
Shikayat Saathi DEMO: Ticket SS-ELE-4822 bill dispute, Indore. Office: MPPKVVCL. Call back in 7 days. Prototype: not sent to any real department.
```

**Cyber fraud (sent at once, before intake ends):**
```
DEMO SS-CYB-4823: Turant 1930 call karein ya cybercrime.gov.in. Bank ko call karke card/UPI band karayein. OTP/PIN kisi ko na batayein. Asli shikayat nahi.
```

### 7.3 Escalation callback

> "नमस्ते, शिकायत साथी से। आपकी शिकायत SS-ELE-4822 को ३० दिन हो गए। क्या समस्या हल हुई?" → no → "अगला कदम **उपभोक्ता शिकायत निवारण फ़ोरम (CGRF)** है। मैंने अर्ज़ी का मसौदा तैयार किया है — यह भी डेमो है, कहीं भेजा नहीं गया।"
> ("Hello, this is Shikayat Saathi. It has been 30 days since your complaint SS-ELE-4822. Has the problem been solved?" → no → "The next step is the Consumer Grievance Redressal Forum (CGRF). I've prepared a draft application. This is also a demo; it has not been sent anywhere.")

Uses `services/escalation.build_draft` with the banner already in place. New `RECIPIENT` entries are needed for `water`, `banking` (Principal Nodal Officer, then RBI Ombudsman via CMS) and `general`.

---

## Sources

- RBI, RB-IOS 2026 FAQ: https://www.rbi.org.in/commonman/Upload/English/FAQs/PDFs/RBIOS01072026.pdf ; scheme text: https://rbidocs.rbi.org.in/rdocs/content/pdfs/SCHEME16012026_A.pdf ; press release: https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=62052
- RBI, limiting liability in unauthorised electronic banking transactions (6 Jul 2017): https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=11040
- RBI CMS portal: https://cms.rbi.org.in
- Electricity (Rights of Consumers) Rules 2020, Gazette (text extracted, rules 4, 5, 13–15): https://merc.gov.in/wp-content/uploads/2022/07/1.-Gazette_Electricity-Rights-of-Consumers-Rules-2020-1.pdf ; PIB: https://pib.gov.in/PressReleasePage.aspx?PRID=1682384
- SERC SoP examples: PSERC Supply Code annexures https://pserc.punjab.gov.in/pdfs/Supply%20Code%20Annexures-1-5.pdf ; OERC https://orierc.org/Orders/regulations/Licensee_s_standard_of_performance.pdf ; FOR model SOP https://forumofregulators.gov.in/Data/study/FOR%20Model%20SOP%20Regulations.pdf
- Ministry of Power, electricity call centre: https://powermin.gov.in/en/content/electricity-call-center
- DARPG CPGRAMS comprehensive guidelines (21 days / appeal 30 days): https://pgportal.gov.in/Home/Preview/Q29tcHJlaGVuc2l2ZUd1aWRlbGluZXNGb3JIYW5kbGluZ1RoZVB1YmxpY0dyaWV2YW5jZXMucGRm
- MP CM Helpline FAQ (181, 7–30 days): https://cmhelpline.mp.gov.in/faq.html ; AYUSH level timelines: https://ayush.mp.gov.in/index.php/en/citizen-corner/lok-seva-guarantee
- I4C / cybercrime portal: https://cybercrime.gov.in ; Sanchar Saathi Chakshu: https://sancharsaathi.gov.in/sfc/
- National Consumer Helpline: https://www.consumerhelpline.gov.in/public/convergenceprogram ; Consumer Protection Jurisdiction Rules 2021 (via SCC Online summary): https://www.scconline.com/blog/post/2022/01/03/pecuniary-jurisdiction-of-district-state-and-national-commissions-revised-vide-consumer-protection-jurisdiction-of-the-district-commission-the-state-commission-and-the-national-commission-rules-2/
- Delhi Jal Board grievance: https://delhijalboard.delhi.gov.in/jalboard/grievance-redressal-mechanism ; Jal Samadhan: https://jalsamadhan.in/Consumer/index
- MHA ERSS 112: https://www.mha.gov.in/emergency-response-support-system-erss ; https://112.gov.in/about ; MP Dial 112: https://dial112.mppolice.gov.in/about.php
- MP women helpline 1090 (news, unverified): https://www.patrika.com/bhopal-news/women-helpline-number-1090-bhopal-police-madhya-pradesh-state-india-5458441/
- Indore water contamination (Bhagirathpura): https://www.business-standard.com/india-news/indore-water-contamination-seven-dead-minister-promises-action-125123100831_1.html
- Indore 311 / IMC numbers and MPPKVVCL 1912 / CGRF Indore: aggregator pages only (unverified), e.g. https://citizen.complainthub.org/t/where-can-you-file-civic-complaints-of-indore-municipal-corporation-imc/1744 , https://complainthub.org/mppkvvcl-western-zone/
