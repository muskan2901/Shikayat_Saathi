"""Formal escalation letter drafts.

Drafts are generated text only. They are not stored, emailed or submitted anywhere. Every draft
carries the banner "DRAFT — NOT SENT TO ANY GOVERNMENT DEPARTMENT" at the top and the bottom.
Recipient names and offices are placeholders in [square brackets] for the admin to fill in.
"""

from dataclasses import dataclass
from datetime import datetime

from app.domain import IST, Category, Priority, utcnow
from app.models import Complaint
from app.schemas import ESCALATION_DRAFT_BANNER

CATEGORY_TITLE = {
    Category.MUNICIPAL: "Municipal services",
    Category.ELECTRICITY: "Electricity supply",
    Category.CYBER_FRAUD: "Cyber financial fraud",
    Category.CONSUMER: "Consumer grievance",
}

RECIPIENT = {
    Category.MUNICIPAL: "The Municipal Commissioner\n[Name of Municipal Corporation / Nagar Nigam]\n{city}",
    Category.ELECTRICITY: "The Executive Engineer (Operations)\n[Name of Electricity Distribution Company]\n{city}",
    Category.CYBER_FRAUD: "The Officer-in-Charge, Cyber Crime Cell\n[District / City Police]\n{city}",
    Category.CONSUMER: "The Nodal Officer, Consumer Grievances\n[Name of Company / District Consumer Commission]\n{city}",
}

SUBCATEGORY_TITLE = {
    "streetlight": "Streetlight not working",
    "garbage": "Garbage not collected",
    "water_supply": "Water supply problem",
    "waterlogging": "Waterlogging",
    "drainage": "Drain or sewer problem",
    "road": "Damaged road or pothole",
    "stray_animals": "Stray animals",
    "outage": "Power cut",
    "billing": "Disputed electricity bill",
    "meter": "Meter problem",
    "voltage": "Voltage problem",
    "hazard": "Electrical safety hazard",
    "connection": "New connection problem",
    "upi_fraud": "UPI / QR code fraud",
    "otp_fraud": "OTP fraud",
    "phishing": "Phishing / fake KYC message",
    "card_fraud": "Card fraud",
    "investment_scam": "Investment or job scam",
    "online_shopping_fraud": "Online shopping fraud",
    "loan_app_fraud": "Loan app fraud",
    "defective": "Defective product",
    "refund": "Refund not received",
    "delivery": "Delivery problem",
    "overcharging": "Overcharging",
    "warranty": "Warranty refused",
    "service": "Deficient service",
}

ACTION_BY_SUBCATEGORY = {
    "streetlight": "Repair or replace the non-functional streetlight(s) at the location above.",
    "garbage": "Arrange immediate collection of the accumulated garbage and restore regular collection.",
    "water_supply": "Inspect the water supply line, restore safe and regular supply, and test water quality.",
    "waterlogging": "Clear the waterlogging and the blocked drainage causing it.",
    "drainage": "Clean, repair or cover the drain / sewer / manhole at the location above.",
    "road": "Repair the damaged road surface and fill the potholes.",
    "stray_animals": "Take appropriate action regarding the stray animals in the area.",
    "outage": "Investigate the repeated power cuts and restore reliable supply.",
    "billing": "Review the disputed bill, verify the meter reading, and issue a corrected bill.",
    "meter": "Inspect and, if faulty, replace the electricity meter.",
    "voltage": "Inspect the supply and correct the voltage problem.",
    "hazard": "Make the exposed or fallen electrical wiring safe immediately.",
    "connection": "Process the pending electricity connection request.",
}
ACTION_BY_CATEGORY = {
    Category.MUNICIPAL: "Inspect the location and resolve the issue described above.",
    Category.ELECTRICITY: "Inspect and resolve the electricity issue described above.",
    Category.CYBER_FRAUD: (
        "Register the complaint, take steps to trace and freeze the defrauded amount, and inform the "
        "complainant of the reference number."
    ),
    Category.CONSUMER: "Resolve the grievance as requested by the complainant (refund, replacement or repair).",
}


@dataclass(frozen=True)
class EscalationDraft:
    subject: str
    recipient: str
    requested_action: str
    body: str
    generated_at: datetime


def _city(location: str) -> str:
    parts = [p.strip() for p in location.split(",") if p.strip()]
    return parts[-2] if len(parts) >= 3 else parts[-1] if parts else "[City]"


def _ist(dt: datetime) -> str:
    local = dt.astimezone(IST)
    return f"{local.day} {local:%B %Y}"


def build_draft(
    complaint: Complaint,
    *,
    recipient: str | None = None,
    requested_action: str | None = None,
    now: datetime | None = None,
) -> EscalationDraft:
    now = now or utcnow()
    category = complaint.category
    issue = SUBCATEGORY_TITLE.get(complaint.subcategory or "", CATEGORY_TITLE[category])
    to = recipient or RECIPIENT[category].format(city=_city(complaint.location))
    action = requested_action or ACTION_BY_SUBCATEGORY.get(complaint.subcategory or "", ACTION_BY_CATEGORY[category])
    subject = f"Request for action on complaint {complaint.ticket_id}: {CATEGORY_TITLE[category]}, {issue}"

    details = [
        f"Reference (simulated ticket): {complaint.ticket_id}",
        f"Category: {CATEGORY_TITLE[category]}",
        f"Issue: {issue}",
        f"Location: {complaint.location}",
    ]
    if complaint.ward:
        details.append(f"Ward: {complaint.ward}")
    if complaint.citizen_name and complaint.citizen_name != "Not provided":
        details.append(f"Complainant: {complaint.citizen_name}")
    details += [
        f"Reported on: {_ist(complaint.created_at)}",
        f"Current status: {complaint.status.value.replace('_', ' ')}",
        f"Priority: {complaint.priority.value}",
    ]

    urgent = (
        ["", "This complaint involves a possible risk to public safety and is requested to be treated as urgent."]
        if complaint.priority is Priority.CRITICAL
        else []
    )
    lines = [
        ESCALATION_DRAFT_BANNER,
        "Generated by the Shikayat Saathi prototype for review only. It has not been sent, emailed or submitted "
        "to any department. Review and complete every [placeholder] before any real use.",
        "",
        f"Date: {_ist(now)}",
        "",
        "To,",
        to,
        "",
        f"Subject: {subject}",
        "",
        "Respected Sir/Madam,",
        "",
        "I am writing to bring the following complaint to your attention and to request your kind action.",
        "",
        *details,
        "",
        "Details of the complaint:",
        complaint.description.strip(),
        "",
        "Requested action:",
        action,
        *urgent,
        "",
        "I request you to kindly look into this matter at the earliest and share an update on the action taken.",
        "",
        "Yours faithfully,",
        "",
        "[Name]",
        "[Designation / Organisation]",
        "[Contact details]",
        "",
        ESCALATION_DRAFT_BANNER,
    ]
    return EscalationDraft(subject=subject, recipient=to, requested_action=action, body="\n".join(lines), generated_at=now)
