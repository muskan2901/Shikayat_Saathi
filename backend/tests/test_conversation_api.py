"""Conversation API and service tests, including idempotent ticket creation and persistence."""

import pytest
from sqlmodel import Session, create_engine, func, select

from app.ai.mock_provider import MockProvider
from app.db import init_db
from app.domain import CONVERSATION_DISCLAIMER, ConversationState
from app.models import Complaint, Conversation, ConversationMessage, StatusEvent
from app.services import conversations as svc
from app.services.tickets import TICKET_RE

DISCLAIMER = (
    "This is a simulated ticket created for the Shikayat Saathi demo. "
    "Your complaint has NOT been submitted to any government department."
)


def start(client, message=None, **extra):
    body = {**({"message": message} if message else {}), **extra}
    res = client.post("/api/conversations", json=body)
    assert res.status_code == 201, res.text
    return res.json()


def say(client, sid, text, expect=200):
    res = client.post(f"/api/conversations/{sid}/messages", json={"text": text})
    assert res.status_code == expect, res.text
    return res.json()


def complaint_count(engine):
    with Session(engine) as s:
        return s.exec(select(func.count()).select_from(Complaint)).one()


def to_confirmation(client):
    turn = start(client, "Meri gali ki light ek mahine se band hai.")
    sid = turn["session_id"]
    turn = say(client, sid, "Vijay Nagar, Indore.")
    assert turn["state"] == "awaiting_confirmation"
    return sid, turn


# ---------------------------------------------------------------- start / get


def test_start_without_message(client):
    turn = start(client)
    assert turn["state"] == "initial"
    assert len(turn["session_id"]) == 32
    assert turn["question"] == "What problem would you like to report?"
    assert turn["reply"].count("?") == 1
    assert turn["ticket"] is None


def test_start_with_message_and_forced_language(client):
    turn = start(client, "Street light is broken", language="hi")
    assert turn["language"] == "hi"
    assert turn["question"] == "यह समस्या कहाँ है? इलाका या वार्ड, और शहर बताइए।"


def test_turn_response_shape(client):
    turn = start(client, "Bijli ka bill galat aaya hai")
    assert turn["category"] == "electricity"
    assert turn["current_field"] == "consumer_number"
    assert turn["optional"] is True
    assert turn["actions"] == [{"id": "skip", "label": "Skip karo"}]
    assert turn["summary"] is None


def test_get_conversation_returns_history_without_admin_data(client):
    sid, _ = to_confirmation(client)
    res = client.get(f"/api/conversations/{sid}")
    assert res.status_code == 200
    body = res.json()
    assert body["state"] == "awaiting_confirmation"
    assert [m["role"] for m in body["messages"]] == ["citizen", "assistant", "citizen", "assistant"]
    assert body["messages"][0]["text"] == "Meri gali ki light ek mahine se band hai."
    assert {i["field"] for i in body["collected"]} == {"category", "issue_type", "location", "duration"}
    for forbidden in ("phone", "complaint_id", "citizen_name", "fields", "notes"):
        assert forbidden not in body


@pytest.mark.parametrize("path", ["/api/conversations/{}", "/api/conversations/{}/cancel"])
def test_unknown_session_404(client, path):
    method = client.get if path.endswith("}") else client.post
    res = method(path.format("0" * 32))
    assert res.status_code == 404


def test_malformed_session_id_422(client):
    assert client.get("/api/conversations/not-a-session").status_code == 422
    assert client.post("/api/conversations/abc/messages", json={"text": "hi"}).status_code == 422


@pytest.mark.parametrize("body", [{"text": ""}, {"text": "   "}, {"text": "x" * 2001}, {}, {"text": "hi", "x": 1}])
def test_message_validation(client, body):
    sid = start(client)["session_id"]
    assert client.post(f"/api/conversations/{sid}/messages", json=body).status_code == 422


def test_start_validation(client):
    assert client.post("/api/conversations", json={"language": "fr"}).status_code == 422
    assert client.post("/api/conversations", json={"message": ""}).status_code == 422


def test_conversation_endpoints_need_no_admin_pin(client):
    sid = start(client, "Garbage not collected")["session_id"]
    assert client.get(f"/api/conversations/{sid}").status_code == 200


# ---------------------------------------------------------------- full flows & tickets


def test_full_flow_creates_simulated_ticket_via_existing_service(client, admin, engine):
    sid, turn = to_confirmation(client)
    assert complaint_count(engine) == 0  # nothing created before confirmation

    final = say(client, sid, "haan")
    assert final["state"] == "completed"
    ticket = final["ticket"]
    assert TICKET_RE.match(ticket["ticket_id"])
    assert ticket["category"] == "municipal"
    assert ticket["priority"] == "medium"
    assert ticket["simulated"] is True
    assert ticket["disclaimer"] == DISCLAIMER == CONVERSATION_DISCLAIMER
    assert DISCLAIMER in final["reply"]
    assert final["question"] is None and final["actions"] == []
    assert complaint_count(engine) == 1

    # The complaint is a normal Milestone 1 complaint, visible to admins.
    page = client.get("/api/complaints", headers=admin).json()
    c = page["items"][0]
    assert c["ticket_id"] == ticket["ticket_id"]
    assert c["location"] == "Vijay Nagar, Indore"
    assert c["subcategory"] == "streetlight"
    assert c["language"] == "hinglish"
    assert c["simulated"] is True
    assert "Meri gali ki light" in c["description"]
    history = client.get(f"/api/complaints/{c['id']}/history", headers=admin).json()
    assert history[0]["changed_by"] == "conversation"


def test_declined_confirmation_creates_no_ticket(client, engine):
    sid, _ = to_confirmation(client)
    turn = say(client, sid, "nahi")
    assert turn["state"] == "review"
    assert turn["ticket"] is None
    assert complaint_count(engine) == 0


def test_cancel_endpoint_creates_no_ticket(client, engine):
    sid, _ = to_confirmation(client)
    res = client.post(f"/api/conversations/{sid}/cancel")
    assert res.status_code == 200
    assert res.json()["state"] == "cancelled"
    assert complaint_count(engine) == 0
    # cancelling twice is harmless
    assert client.post(f"/api/conversations/{sid}/cancel").json()["state"] == "cancelled"
    # "start over" reopens the same session
    assert say(client, sid, "start over")["state"] == "initial"


def test_cancel_after_ticket_is_rejected(client):
    sid, _ = to_confirmation(client)
    say(client, sid, "haan")
    res = client.post(f"/api/conversations/{sid}/cancel")
    assert res.status_code == 409


def test_duplicate_confirmation_creates_one_ticket(client, engine):
    sid, _ = to_confirmation(client)
    first = say(client, sid, "haan")
    second = say(client, sid, "haan")
    third = say(client, sid, "yes, confirm")
    assert complaint_count(engine) == 1
    assert second["ticket"]["ticket_id"] == first["ticket"]["ticket_id"] == third["ticket"]["ticket_id"]
    assert "pehle hi ban chuka hai" in second["reply"]
    assert DISCLAIMER in second["reply"]


def test_concurrent_confirmations_create_one_ticket(engine):
    """Two sessions load the same conversation in awaiting_confirmation and both confirm."""
    ai = MockProvider()
    with Session(engine) as s:
        conv, _ = svc.start_conversation(s, ai, message="Garbage not collected in Koramangala, Bengaluru for 6 days")
        sid = conv.id
        assert conv.state is ConversationState.AWAITING_CONFIRMATION

    with Session(engine) as a, Session(engine) as b:
        conv_a, conv_b = svc.get_conversation(a, sid), svc.get_conversation(b, sid)
        assert conv_a.state is conv_b.state is ConversationState.AWAITING_CONFIRMATION
        _, turn_a = svc.post_message(a, ai, sid, "yes")
        _, turn_b = svc.post_message(b, ai, sid, "yes")  # b loaded stale state before a committed
    assert turn_a.ticket.ticket_id == turn_b.ticket.ticket_id
    assert complaint_count(engine) == 1


def test_ticket_claim_is_atomic(engine):
    ai = MockProvider()
    with Session(engine) as s:
        conv, _ = svc.start_conversation(s, ai, message="Garbage not collected in Koramangala, Bengaluru for 6 days")
        data = svc._load(conv)
        first = svc._create_ticket_once(s, conv, data, conv.created_at)
        second = svc._create_ticket_once(s, conv, data, conv.created_at)
    assert first is not None and second is None


def test_failed_creation_rolls_back_claim(engine, monkeypatch):
    ai = MockProvider()

    def boom(*a, **k):
        raise RuntimeError("db down")

    monkeypatch.setattr(svc, "create_complaint", boom)
    with Session(engine) as s:
        conv, _ = svc.start_conversation(s, ai, message="Garbage not collected in Koramangala, Bengaluru for 6 days")
        sid = conv.id
        with pytest.raises(RuntimeError):
            svc.post_message(s, ai, sid, "yes")
    with Session(engine) as s:
        assert svc.get_conversation(s, sid).state is ConversationState.AWAITING_CONFIRMATION
    assert complaint_count(engine) == 0


def test_cyber_fraud_flow_end_to_end(client, admin):
    turn = start(client, "UPI se paise kat gaye, fraud hua hai")
    assert [n["kind"] for n in turn["safety_notices"]] == ["cyber_fraud"]
    assert "1930" in turn["reply"] and "https://cybercrime.gov.in/" in turn["reply"]
    sid = turn["session_id"]
    say(client, sid, "Amount 5000 nahi, 15000 tha")
    say(client, sid, "2 ghante pehle")
    say(client, sid, "skip")
    turn = say(client, sid, "Pune")
    assert {i["field"]: i["value"] for i in turn["summary"]}["amount"] == "₹15,000"
    final = say(client, sid, "haan")
    assert final["ticket"]["priority"] == "high"  # existing 24-hour rule, via incident_at
    assert "1930" in " ".join(final["ticket"]["next_steps"])
    c = client.get("/api/complaints", headers=admin).json()["items"][0]
    assert c["incident_at"] is not None and c["location"] == "Pune"


def test_hazard_flow_is_critical(client):
    turn = start(client, "हमारी गली में बिजली का नंगा तार लटक रहा है")
    assert [n["kind"] for n in turn["safety_notices"]] == ["hazard"]
    sid = turn["session_id"]
    say(client, sid, "कंकड़बाग, पटना")
    say(client, sid, "दो दिन से")
    final = say(client, sid, "हाँ")
    assert final["ticket"]["priority"] == "critical"
    assert final["ticket"]["priority_label"] == "गंभीर"
    assert DISCLAIMER in final["reply"]  # English disclaimer always present
    assert "किसी भी सरकारी विभाग को नहीं भेजी गई" in final["ticket"]["disclaimer_localized"]


def test_hazard_mentioned_later_still_raises_priority(client):
    turn = start(client, "Street light kharab hai")
    sid = turn["session_id"]
    say(client, sid, "Vijay Nagar, Indore, aur wahan nanga taar latak raha hai")
    say(client, sid, "2 din se")
    final = say(client, sid, "haan")
    assert final["ticket"]["priority"] == "critical"


def test_consumer_flow(client):
    turn = start(client, "Product defective nikla")
    sid = turn["session_id"]
    assert turn["current_field"] == "product"
    for msg in ["washing machine", "LG", "skip", "32000", "replacement", "Ahmedabad"]:
        turn = say(client, sid, msg)
    assert turn["state"] == "awaiting_confirmation"
    final = say(client, sid, "yes")
    assert final["ticket"]["category"] == "consumer"
    assert final["ticket"]["priority"] == "low"
    assert "1915" in " ".join(final["ticket"]["next_steps"])


def test_every_ticket_response_has_disclaimer(client):
    flows = [
        ["Garbage not collected in Koramangala, Bengaluru for 6 days", "yes"],
        ["हमारी गली में कूड़ा नहीं उठाया गया", "गोमती नगर, लखनऊ", "5 दिन से", "हाँ"],
        ["Street light kharab hai", "Vijay Nagar, Indore", "ek hafte se", "haan"],
    ]
    for flow in flows:
        sid = start(client, flow[0])["session_id"]
        for msg in flow[1:]:
            turn = say(client, sid, msg)
        assert turn["ticket"]["disclaimer"] == DISCLAIMER
        assert DISCLAIMER in turn["reply"]
        detail = client.get(f"/api/conversations/{sid}").json()
        assert detail["ticket"]["disclaimer"] == DISCLAIMER


def test_no_reply_claims_real_submission(client):
    sid, _ = to_confirmation(client)
    final = say(client, sid, "haan")
    low = final["reply"].lower()
    for phrase in ("has been submitted to", "forwarded to the", "registered with", "the department has received",
                   "we have contacted", "money has been frozen"):
        assert phrase not in low


def test_otp_never_stored(client, engine):
    turn = start(client, "Mera OTP 482913 hai, kisi ne call karke maanga aur 9999 rupaye kat gaye")
    assert turn["safety_notices"][0]["kind"] == "sensitive"
    with Session(engine) as s:
        texts = [m.text for m in s.exec(select(ConversationMessage)).all()]
        conv = s.get(Conversation, turn["session_id"])
        assert all("482913" not in t for t in texts)
        assert "482913" not in conv.description


# ---------------------------------------------------------------- persistence


def test_session_survives_database_reload(tmp_path):
    url = f"sqlite:///{tmp_path}/persist.db"
    ai = MockProvider()

    eng1 = create_engine(url)
    init_db(eng1)
    with Session(eng1) as s:
        conv, _ = svc.start_conversation(s, ai, message="UPI se paise kat gaye, fraud hua hai")
        svc.post_message(s, ai, conv.id, "15000")
        sid = conv.id
    eng1.dispose()  # simulate a server restart

    eng2 = create_engine(url)
    with Session(eng2) as s:
        conv = svc.get_conversation(s, sid)
        assert conv.state is ConversationState.COLLECTING
        assert conv.current_field == "incident_at"
        assert conv.fields["amount"] == 15000
        assert "cyber_fraud" in conv.safety_shown
        conv, turn = svc.post_message(s, ai, sid, "Galat hai")  # correction still knows the last answer
        assert conv.current_field == "amount"
        conv, _ = svc.post_message(s, ai, sid, "18000")
        for msg in ["kal raat 9 baje hua", "skip", "Pune"]:
            conv, _ = svc.post_message(s, ai, sid, msg)
        conv, turn = svc.post_message(s, ai, sid, "haan")
        assert turn.ticket is not None
        assert s.exec(select(func.count()).select_from(StatusEvent)).one() == 1
        assert len(svc.get_messages(s, sid)) == 16
    eng2.dispose()


def test_api_session_continues_across_new_db_sessions(client, engine):
    sid = start(client, "Street light kharab hai")["session_id"]
    # Each request opens a fresh DB session; state must come from the database.
    with Session(engine) as s:
        assert svc.get_conversation(s, sid).current_field == "location"
    turn = say(client, sid, "Vijay Nagar, Indore")
    assert turn["current_field"] == "duration"
