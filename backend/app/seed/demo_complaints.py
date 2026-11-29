"""~300 SIMULATED complaints across 11 states, 7 departments and the last 60 days, so dashboards look real.

Deterministic (fixed random seed) and idempotent (seed_key demo-v1-NNNN). Phone numbers are made up
(+91 90000 xxxxx) and calling is disabled for seeded rows. Follow-up reminders, update calls and call
transcripts created here are marked simulated=True and never touch the voice platform or an SMS provider.
"""

import logging
import random
from datetime import datetime, timedelta

from sqlmodel import Session, col, select

from app.console_models import (
    AppUser, CallRecord, FollowUpAttempt, FollowUpTask, GeoArea, GeoDistrict, Note, NotificationOutbox,
)
from app.domain import Language, Status, as_utc, utcnow
from app.models import Complaint
from app.services import followups, intake
from app.services import complaints as legacy

log = logging.getLogger(__name__)

COUNT = 3000
PREFIX = "demo-v1-"

# (department, subcategory, Hindi, Hinglish, English summary)
TEXTS = [
    ("electricity", "outage", "हमारे मोहल्ले में कल रात से बिजली नहीं है, बच्चे पढ़ नहीं पा रहे।",
     "Kal raat se light nahi hai poore mohalle mein.", "No power in the locality since last night"),
    ("electricity", "outage", "दिन में चार-पाँच बार बिजली जाती है, पूरे हफ़्ते से यही हाल है।",
     "Din mein 4-5 baar light jaati hai, hafte bhar se.", "Frequent power cuts for a week"),
    ("electricity", "billing", "इस महीने का बिजली बिल चार हज़ार आया है, हमेशा आठ सौ आता था।",
     "Is mahine ka bijli bill 4000 aa gaya, normally 800 aata hai.", "Electricity bill five times higher than usual"),
    ("electricity", "meter", "मीटर बहुत तेज़ भाग रहा है, कोई देखने नहीं आया।",
     "Meter bahut tez bhaag raha hai.", "Meter running fast"),
    ("electricity", "voltage", "वोल्टेज इतना कम है कि पंखा भी धीरे चलता है।",
     "Voltage kam hai, pankha dheere chalta hai.", "Low voltage, appliances not working"),
    ("electricity", "hazard", "खंभे से चिंगारी निकल रही है और तार नीचे लटक रहा है।",
     "Khambe pe chingari nikal rahi hai, taar latak raha hai.", "Sparking pole with a hanging wire"),
    ("electricity", "connection", "नए कनेक्शन के लिए एक महीना पहले आवेदन किया था, अभी तक कुछ नहीं हुआ।",
     "New connection ke liye mahina bhar pehle apply kiya tha.", "New connection pending for a month"),
    ("municipal", "streetlight", "हमारी गली की स्ट्रीट लाइट दस दिन से बंद है, रात को बहुत अँधेरा रहता है।",
     "Gali ki light 10 din se band hai.", "Streetlight off for 10 days"),
    ("municipal", "garbage", "कचरा गाड़ी तीन दिन से नहीं आई, कचरे के ढेर लग गए हैं।",
     "Kachra gaadi teen din se nahi aayi.", "Garbage not collected for three days"),
    ("municipal", "road", "सड़क पर बड़ा गड्ढा है, कल एक स्कूटी गिर गई।",
     "Road pe bada gaddha hai, scooty gir gayi.", "Large pothole caused a two-wheeler fall"),
    ("municipal", "drainage", "नाली चोक है, गंदा पानी सड़क पर बह रहा है।",
     "Nali chok hai, ganda paani sadak pe.", "Blocked drain overflowing onto the road"),
    ("municipal", "waterlogging", "बारिश में पूरा मोहल्ला भर जाता है, घरों में पानी घुस गया।",
     "Baarish mein poora mohalla bhar jaata hai.", "Waterlogging entering houses"),
    ("municipal", "stray_animals", "गली में आवारा कुत्ते बच्चों के पीछे भागते हैं।",
     "Gali mein awara kutte bachchon ke peeche bhaagte hain.", "Aggressive stray dogs"),
    ("water", "no_supply", "नल में दो दिन से पानी नहीं आया।", "Nal mein do din se paani nahi aaya.",
     "No tap water for two days"),
    ("water", "contaminated", "नर्मदा का पानी गंदा और बदबूदार आ रहा है, कई लोग बीमार हैं।",
     "Narmada ka paani ganda aur badboo wala aa raha hai.", "Dirty, foul-smelling tap water; people sick"),
    ("water", "low_pressure", "पानी का प्रेशर इतना कम है कि टंकी नहीं भरती।",
     "Pressure itna kam ki tanki nahi bharti.", "Water pressure too low to fill the tank"),
    ("water", "pipeline_leak", "पाइपलाइन फूटी है, सड़क पर पानी बह रहा है।",
     "Pipeline phooti hai, paani beh raha hai.", "Burst pipeline wasting water"),
    ("water", "tanker", "टैंकर हफ़्ते में एक बार भी नहीं आता।", "Tanker hafte mein ek baar bhi nahi aata.",
     "Water tanker not arriving"),
    ("cyber_fraud", "otp_fraud", "किसी ने KYC बोलकर OTP लिया और बीस हज़ार कट गए।",
     "KYC bolke OTP liya, 20,000 kat gaye.", "Lost Rs 20,000 after sharing OTP for fake KYC"),
    ("cyber_fraud", "upi_fraud", "UPI पर collect request accept किया, पाँच हज़ार चले गए।",
     "UPI pe collect request accept kiya, 5000 chale gaye.", "Rs 5,000 lost through a UPI collect request"),
    ("cyber_fraud", "investment_scam", "टेलीग्राम टास्क स्कैम में पचास हज़ार गए।",
     "Telegram task scam mein 50k gaye.", "Lost Rs 50,000 in a Telegram task scam"),
    ("cyber_fraud", "loan_app_fraud", "लोन ऐप वाले फ़ोटो वायरल करने की धमकी दे रहे हैं।",
     "Loan app wale photo viral karne ki dhamki de rahe.", "Loan app threatening to leak photos"),
    ("banking", "failed_txn_not_reversed", "ATM से पैसे नहीं निकले पर खाते से कट गए।",
     "ATM se paise nahi nikle par account se kat gaye.", "ATM debit without cash, not reversed"),
    ("banking", "charges_dispute", "बैंक ने बिना बताए चार्ज काट लिए।", "Bank ne bina bataye charges kaate.",
     "Unexplained bank charges"),
    ("banking", "pension_deposit", "चार महीने से पेंशन खाते में नहीं आई।", "Char mahine se pension nahi aayi.",
     "Pension not credited for four months"),
    ("banking", "account_kyc_freeze", "KYC के नाम पर खाता बंद कर दिया है।", "KYC ke naam pe account freeze hai.",
     "Account frozen for KYC"),
    ("consumer", "defective", "नया फ़ोन दस दिन में खराब हो गया, दुकानदार बदल नहीं रहा।",
     "Naya phone 10 din mein kharab, dukandaar badal nahi raha.", "New phone defective, shop refuses replacement"),
    ("consumer", "refund", "ऑनलाइन ऑर्डर आया ही नहीं, रिफ़ंड नहीं मिला।", "Online order aaya hi nahi, refund nahi mila.",
     "Online order never delivered, no refund"),
    ("consumer", "overcharging", "दुकानदार ने MRP से ज़्यादा पैसे लिए।", "MRP se zyada paise liye.",
     "Charged above MRP"),
    ("consumer", "telecom_dth", "DTH रिचार्ज किया पर चैनल बंद हैं।", "DTH recharge kiya, channel band.",
     "DTH channels off after recharge"),
    ("general", "ration_pds", "राशन दुकान वाला गेहूँ कम देता है।", "Ration dukaan wala gehun kam deta hai.",
     "Ration shop giving less wheat"),
    ("general", "pension_scheme", "वृद्धा पेंशन चार महीने से नहीं आई।", "Vridha pension 4 mahine se nahi aayi.",
     "Old-age pension not received"),
    ("general", "certificate_delay", "जाति प्रमाण पत्र दो महीने से नहीं बन रहा।",
     "Jaati praman patra nahi ban raha.", "Caste certificate delayed"),
    ("general", "health_facility", "अस्पताल में डॉक्टर नहीं बैठते।", "Hospital mein doctor nahi baithte.",
     "Doctors absent at the government hospital"),
]
DEPT_WEIGHTS = {"electricity": 22, "municipal": 22, "water": 16, "cyber_fraud": 12, "banking": 8, "consumer": 10,
                "general": 10}
NAMES = ["Sunita Bai", "Ramesh Yadav", "Priya Sharma", "Mohd. Aslam", "Lakshmi Iyer", "Gurpreet Kaur", "Anita Devi",
         "Rahul Verma", "Fatima Begum", "Suresh Patil", "Kavya Reddy", "Arun Mishra", "Meera Nair", "Vikram Singh",
         "Pooja Gupta", "Imran Qureshi", "Sarita Kumari", "Deepak Joshi", "Neelam Chauhan", "Ravi Shankar",
         "Asha Pandey", "Joseph D'Souza", "Rekha Rani", "Manoj Tiwari", "Shabana Khan", "Harish Rao", "Geeta Bhatt",
         "Sanjay Das", "Usha Mehta", "Abdul Rahman"]


def _pick_status(rng: random.Random, age_days: float) -> Status:
    if age_days < 1:
        table = [(Status.NEW, 0.6), (Status.ACKNOWLEDGED, 0.3), (Status.IN_PROGRESS, 0.1)]
    elif age_days < 5:
        table = [(Status.NEW, 0.15), (Status.ACKNOWLEDGED, 0.25), (Status.IN_PROGRESS, 0.3),
                 (Status.ESCALATED, 0.05), (Status.RESOLVED, 0.25)]
    else:
        table = [(Status.NEW, 0.06), (Status.ACKNOWLEDGED, 0.08), (Status.IN_PROGRESS, 0.14),
                 (Status.ESCALATED, 0.07), (Status.RESOLVED, 0.42), (Status.CLOSED, 0.17), (Status.REJECTED, 0.06)]
    r, acc = rng.random(), 0.0
    for s, p in table:
        acc += p
        if r <= acc:
            return s
    return table[-1][0]


PATHS = {
    Status.NEW: [], Status.ACKNOWLEDGED: [Status.ACKNOWLEDGED],
    Status.IN_PROGRESS: [Status.ACKNOWLEDGED, Status.IN_PROGRESS],
    Status.ESCALATED: [Status.ACKNOWLEDGED, Status.ESCALATED],
    Status.RESOLVED: [Status.ACKNOWLEDGED, Status.IN_PROGRESS, Status.RESOLVED],
    Status.CLOSED: [Status.ACKNOWLEDGED, Status.IN_PROGRESS, Status.RESOLVED, Status.CLOSED],
    Status.REJECTED: [Status.ACKNOWLEDGED, Status.REJECTED],
}
NOTES = {
    Status.ACKNOWLEDGED: "Seen; forwarded to the field team (simulated).",
    Status.IN_PROGRESS: "Field team visited the site (simulated).",
    Status.ESCALATED: "Needs the senior engineer's approval (simulated).",
    Status.RESOLVED: "Work completed; citizen informed (simulated).",
    Status.CLOSED: "Closed after citizen confirmation (simulated).",
    Status.REJECTED: "Not under this department; citizen advised (simulated).",
}


def seed_demo_complaints(session: Session, count: int = COUNT, now: datetime | None = None) -> int:
    now = now or utcnow()
    existing = set(session.exec(select(Complaint.seed_key).where(col(Complaint.seed_key).startswith(PREFIX))).all())
    if len(existing) >= count:
        return 0
    rng = random.Random(20261128)
    districts = session.exec(select(GeoDistrict)).all()
    if not districts:
        log.warning("Demo complaints skipped: no geography seeded yet")
        return 0
    weights = [6 if d.lgd_code == 435 else 3 if d.state_code == 23 else 1.5 if d.lgd_code in (519, 162, 77, 572) else 1
               for d in districts]
    areas_by_d: dict[int, list[GeoArea]] = {}
    for a in session.exec(select(GeoArea)).all():
        areas_by_d.setdefault(a.district_code, []).append(a)
    texts_by_d: dict[str, list] = {}
    for t in TEXTS:
        texts_by_d.setdefault(t[0], []).append(t)
    depts, dweights = list(DEPT_WEIGHTS), list(DEPT_WEIGHTS.values())
    inserted = 0
    for i in range(1, count + 1):
        # Draw every random value even for rows that exist, so the sequence (and each row) is stable.
        key = f"{PREFIX}{i:04d}"
        d = rng.choices(districts, weights)[0]
        area = rng.choice(areas_by_d.get(d.lgd_code, [None])) if rng.random() < 0.85 else None  # type: ignore[list-item]
        dept = rng.choices(depts, dweights)[0]
        _, sub, hi, hing, en = rng.choice(texts_by_d[dept])
        lang = rng.choices(["hi", "hinglish", "en"], [55, 27, 18])[0]
        desc = {"hi": hi, "hinglish": hing, "en": en + "."}[lang]
        age_days = 60 * (rng.random() ** 1.7)
        created = now - timedelta(days=age_days, minutes=rng.randint(0, 600))
        voice = rng.random() < 0.7
        unmapped = rng.random() < 0.03
        phone = f"+9190000{rng.randint(10000, 99999)}" if rng.random() < 0.9 else None
        name = rng.choice(NAMES)
        target = _pick_status(rng, age_days)
        speed = rng.uniform(0.25, 1.9)  # >1 = resolved after the SLA (breach)
        rnd_note, rnd_cb, rnd_fu = rng.random(), rng.random(), rng.random()
        if key in existing:
            continue
        c = intake.create_record(session, intake.Intake(
            department_code=dept, subcategory=sub, description=desc, summary_en=en, citizen_name=name, phone=phone,
            location_text=(f"{area.name_en}, {d.name_en}" if area else d.name_en) if not unmapped else "Near the bus stand",
            state_code=None if unmapped else d.state_code, district_code=None if unmapped else d.lgd_code,
            area_code=None if unmapped or area is None else area.lgd_code,
            language={"hi": Language.HI, "hinglish": Language.HINGLISH, "en": Language.EN}[lang], language_code=lang,
            source="voice" if voice else "web", provider_call_id=f"demo-call-{i:04d}" if voice else None,
            incident_at=created - timedelta(hours=rng.randint(1, 30)) if dept == "cyber_fraud" else None,
        ), created_at=created, seed_key=key, created_by="seed", national_ticket=voice,
            status_note="Simulated complaint created (demo data)")
        session.commit()
        lead = session.get(AppUser, c.primary_assignee_id) if c.primary_assignee_id else None
        actor = f"{lead.name} (sample)"[:50] if lead else "officer (sample)"
        sla_hours = (as_utc(c.sla_due_at) - as_utc(c.created_at)) / timedelta(hours=1) if c.sla_due_at else 72
        steps = PATHS[target]
        end_at = min(as_utc(created) + timedelta(hours=sla_hours * speed), now - timedelta(minutes=5))
        for n, st in enumerate(steps, start=1):
            at = as_utc(created) + (end_at - as_utc(created)) * (n / len(steps)) ** 1.5
            legacy.update_status(session, c.id, st, note=NOTES[st], changed_by=actor, at=at,  # type: ignore[arg-type]
                                 actor_user_id=lead.id if lead else None, citizen_visible=st in (
                                     Status.RESOLVED, Status.REJECTED), close_followups=False)
        session.refresh(c)
        if rnd_note < 0.3:
            session.add(Note(complaint_id=c.id, author_user_id=lead.id if lead else None,  # type: ignore[arg-type]
                             author_name=actor, visibility="internal",
                             text="Spoke to the line staff; site visit planned (simulated).",
                             created_at=min(as_utc(created) + timedelta(hours=3), now)))
        if voice:
            session.add(CallRecord(
                provider_call_id=f"demo-call-{i:04d}", kind="inbound", complaint_id=c.id, direction="inbound",
                status="completed", duration_s=rng.randint(80, 320), simulated=True,
                received_at=as_utc(created) + timedelta(minutes=5),
                transcript_redacted=[
                    {"speaker": "agent", "text": "नमस्ते, शिकायत साथी में आपका स्वागत है। यह एक डेमो सेवा है।"},
                    {"speaker": "citizen", "text": desc},
                    {"speaker": "agent", "text": "मैं पढ़कर सुनाती हूँ — क्या यह सही है?"},
                    {"speaker": "citizen", "text": "हाँ, सही है।"},
                    {"speaker": "agent", "text": f"आपकी शिकायत दर्ज हो गई है। नंबर {c.ticket_id[-6:]}।"},
                ]))
        if c.status in (Status.RESOLVED, Status.CLOSED) and c.resolved_at:
            session.add(NotificationOutbox(
                complaint_id=c.id, audience="citizen", channel="citizen_update", template="citizen_update",
                text="Resolved update call (simulated)", status="simulated", simulated=True,
                outcome="connected_and_delivered" if rnd_cb < 0.72 else "no_answer",
                created_at=as_utc(c.resolved_at) + timedelta(hours=1)))
        if c.sla_due_at and c.status != Status.NEW and rnd_fu < 0.8:
            due = as_utc(c.sla_due_at)
            if due < now and (c.resolved_at is None or as_utc(c.resolved_at) > due):
                done = as_utc(c.resolved_at) if c.resolved_at else None
                task = FollowUpTask(complaint_id=c.id, trigger="resolve_overdue", opened_at=due,  # type: ignore[arg-type]
                                    status="satisfied" if done else "exhausted", simulated=True,
                                    closed_at=done or min(due + timedelta(hours=12), now),
                                    closed_reason="officer acted (simulated)" if done else "ladder exhausted (simulated)")
                session.add(task)
                session.flush()
                ladder = [("assignee", "sms", 1, "delivered"), ("assignee", "voice", 2, rng.choice(["answered", "no_answer"])),
                          ("office_head", "sms", 6, "delivered"), ("super_admin", "console", 12, None)]
                for step, (level, channel, h, outcome) in enumerate(ladder):
                    at = due + timedelta(hours=h)
                    if at > now or (done and at > done):
                        break
                    session.add(FollowUpAttempt(task_id=task.id, complaint_id=c.id, step=step, level=level,  # type: ignore[arg-type]
                                                target_user_id=lead.id if lead and level == "assignee" else None,
                                                target_name=lead.name if lead and level == "assignee" else None,
                                                channel=channel, status="simulated" if channel != "console" else "console",
                                                outcome=outcome, simulated=True, at=at))
        session.commit()
        inserted += 1
    followups.mark_breaches(session, now)
    session.commit()
    log.info("Seeded %s simulated demo complaints", inserted)
    return inserted
