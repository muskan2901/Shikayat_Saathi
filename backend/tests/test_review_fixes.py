"""Tests for the four review fixes: location wording, electricity helpline, "kal" ambiguity, crash recovery."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import inspect, text, update
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, SQLModel, create_engine, func, select

from app.ai import parsers as P
from app.ai.mock_provider import MockProvider
from app.db import init_db
from app.domain import Category, ConversationState as S
from app.engine.i18n import STRINGS
from app.engine.state_machine import ConversationEngine, SessionData
from app.models import Complaint, Conversation
from app.schemas import ComplaintCreate
from app.services import conversations as svc
from app.services.complaints import create_complaint

NOW = datetime(2025, 11, 27, 12, 0, tzinfo=UTC)  # 17:30 IST
ai = MockProvider()


def complaint_count(engine):
    with Session(engine) as s:
        return s.exec(select(func.count()).select_from(Complaint)).one()


# =============================================================== 1. location question


def test_location_question_asks_where_the_problem_is():
    q = STRINGS["q.location"]
    hinglish = [v for k, v in q.items() if k.value == "hinglish"][0]
    assert hinglish.startswith("Yeh problem kis area ya ward mein hai?")
    for text_ in q.values():
        assert "rehte" not in text_ and "live" not in text_.lower()
        assert text_.count("?") == 1


# =============================================================== 2. electricity helpline


def test_no_universal_1912_anywhere():
    for key, texts in STRINGS.items():
        for text_ in texts.values():
            assert "1912" not in text_, key


def test_electricity_guidance_points_to_provider():
    hazard = STRINGS["safety.hazard"]
    nxt = STRINGS["next.electricity"]
    en = [v for k, v in hazard.items() if k.value == "en"][0]
    assert "electricity provider's emergency number, printed on your electricity bill" in en
    assert "complaint number on your bill" in [v for k, v in nxt.items() if k.value == "en"][0]


# =============================================================== 3. "kal" = yesterday or tomorrow


@pytest.mark.parametrize("text_,word", [("kal raat 9 baje", "kal"), ("कल रात 9 बजे", "kal"), ("kal", "kal"),
                                        ("parso", "parso"), ("parso shaam", "parso")])
def test_kal_without_tense_is_ambiguous(text_, word):
    assert P.parse_when(text_, NOW) == {P.AMBIGUOUS_KEY: word}


@pytest.mark.parametrize(
    "text_,direction",
    [("kal raat 9 baje hua", "past"), ("kal mere paise kat gaye", "past"), ("कल रात को हुआ", "past"),
     ("kal aayega", "future"), ("kal 5 baje hoga", "future"), ("kal raat 9 baje", None),
     ("hua tha aur hoga bhi", None)],
)
def test_tense_resolves_kal(text_, direction):
    assert P.day_direction(text_) == direction


def test_day_hint_resolves_kal():
    past = P.parse_when("kal raat 9 baje", NOW, day_hint="past")
    future = P.parse_when("kal raat 9 baje", NOW, day_hint="future")
    assert datetime.fromisoformat(past["iso"]).date().isoformat() == "2025-11-26"
    assert datetime.fromisoformat(future["iso"]).date().isoformat() == "2025-11-28"


def test_kal_se_duration_is_unaffected():
    assert P.parse_duration("kal se light nahi hai") == "1 day"  # "since kal" can only be the past


def test_extraction_never_guesses_kal():
    got = ai.extract("UPI fraud kal raat 9 baje", Category.CYBER_FRAUD, NOW)
    assert "incident_at" not in got
    got = ai.extract("UPI fraud kal raat 9 baje hua", Category.CYBER_FRAUD, NOW)
    assert got["incident_at"]["iso"].startswith("2025-11-26T15:30")


@pytest.fixture()
def engine_():
    return ConversationEngine(MockProvider())


def to_incident_question(eng):
    s = SessionData()
    eng.start(s, "UPI se paise kat gaye, fraud hua hai", NOW)
    eng.handle(s, "15000", NOW)
    assert s.current_field == "incident_at"
    return s


def test_ambiguous_kal_asks_one_clarifying_question(engine_):
    s = to_incident_question(engine_)
    turn = engine_.handle(s, "kal raat 9 baje", NOW)
    assert "incident_at" not in s.fields
    assert s.pending == {"field": "incident_at", "text": "kal raat 9 baje", "word": "kal"}
    assert turn.question == "'Kal' se aapka matlab beeta hua kal (yesterday) hai ya aane wala kal (tomorrow)?"
    assert turn.reply(s.language).count("?") == 1
    assert turn.actions == ["day_past", "day_future"]


def test_answer_yesterday_stores_and_continues(engine_):
    s = to_incident_question(engine_)
    engine_.handle(s, "kal raat 9 baje", NOW)
    engine_.handle(s, "beeta hua kal", NOW)
    assert s.pending is None
    assert s.fields["incident_at"]["iso"].startswith("2025-11-26T15:30")  # 21:00 IST yesterday
    assert s.current_field == "transaction_ref"


def test_answer_tomorrow_is_rejected_as_future_and_reasked(engine_):
    s = to_incident_question(engine_)
    engine_.handle(s, "kal raat 9 baje", NOW)
    turn = engine_.handle(s, "aane wala", NOW)
    assert turn.error == "future_date"
    assert "incident_at" not in s.fields and s.pending is None
    assert s.current_field == "incident_at"
    assert turn.question.startswith("Yeh kab hua?")


def test_unclear_answer_to_day_question_reasks_it(engine_):
    s = to_incident_question(engine_)
    engine_.handle(s, "kal raat 9 baje", NOW)
    turn = engine_.handle(s, "haan", NOW)
    assert s.pending is not None
    assert turn.question.startswith("'Kal' se aapka matlab")


def test_repeat_during_clarification(engine_):
    s = to_incident_question(engine_)
    first = engine_.handle(s, "kal raat 9 baje", NOW)
    again = engine_.handle(s, "repeat karo", NOW)
    assert again.question == first.question


def test_correction_abandons_clarification(engine_):
    s = to_incident_question(engine_)
    engine_.handle(s, "kal raat 9 baje", NOW)
    engine_.handle(s, "Amount 15000 nahi, 18000 tha", NOW)
    assert s.pending is None
    assert s.fields["amount"] == 18000


def test_english_tomorrow_needs_no_clarification(engine_):
    s = to_incident_question(engine_)
    turn = engine_.handle(s, "tomorrow 9 am", NOW)
    assert s.pending is None and turn.error == "future_date"


def test_parso_question(engine_):
    s = to_incident_question(engine_)
    turn = engine_.handle(s, "parso", NOW)
    assert turn.question == "'Parso' se aapka matlab beeta hua parso hai ya aane wala parso?"


def test_kal_in_purchase_date_and_correction(engine_):
    s = SessionData()
    for msg in ["Product defective nikla", "washing machine", "LG"]:
        engine_.start(s, msg, NOW) if not s.description else engine_.handle(s, msg, NOW)
    assert s.current_field == "purchase_date"
    engine_.handle(s, "kal", NOW)
    assert s.pending and s.pending["field"] == "purchase_date"
    engine_.handle(s, "yesterday", NOW)
    assert s.fields["purchase_date"]["iso"].startswith("2025-11-26")


def test_pending_clarification_survives_restart(tmp_path):
    url = f"sqlite:///{tmp_path}/pending.db"
    eng1 = create_engine(url)
    init_db(eng1)
    with Session(eng1) as s:
        conv, _ = svc.start_conversation(s, ai, message="UPI se paise kat gaye, fraud hua hai")
        svc.post_message(s, ai, conv.id, "15000")
        _, turn = svc.post_message(s, ai, conv.id, "kal raat 9 baje")
        sid = conv.id
        assert turn.actions == ["day_past", "day_future"]
    eng1.dispose()
    eng2 = create_engine(url)
    with Session(eng2) as s:
        assert svc.get_conversation(s, sid).pending["word"] == "kal"
        conv, _ = svc.post_message(s, ai, sid, "yesterday")
        assert conv.pending is None and "incident_at" in conv.fields
    eng2.dispose()


def test_day_actions_have_labels(client):
    sid = client.post("/api/conversations", json={"message": "UPI se paise kat gaye, fraud hua hai"}).json()["session_id"]
    client.post(f"/api/conversations/{sid}/messages", json={"text": "15000"})
    turn = client.post(f"/api/conversations/{sid}/messages", json={"text": "kal raat 9 baje"}).json()
    assert turn["actions"] == [{"id": "day_past", "label": "Beeta hua"}, {"id": "day_future", "label": "Aane wala"}]
    assert turn["error"] == "ambiguous_day"


# =============================================================== 4. crash recovery


def _awaiting(session):
    conv, _ = svc.start_conversation(session, ai, message="Garbage not collected in Koramangala, Bengaluru for 6 days")
    assert conv.state is S.AWAITING_CONFIRMATION
    return conv.id


def test_complaint_row_records_its_conversation(client, engine):
    sid = client.post("/api/conversations", json={"message": "Garbage not collected in Koramangala, Bengaluru for 6 days"}).json()["session_id"]
    client.post(f"/api/conversations/{sid}/messages", json={"text": "yes"})
    with Session(engine) as s:
        c = s.exec(select(Complaint)).one()
        assert c.conversation_id == sid


def test_unique_conversation_id_blocks_second_complaint(session):
    data = ComplaintCreate(category=Category.MUNICIPAL, description="Garbage not collected.", citizen_name="x",
                           location="Pune")
    create_complaint(session, data, conversation_id="a" * 32)
    with pytest.raises(IntegrityError):
        create_complaint(session, data, conversation_id="a" * 32)


def test_crash_after_creation_before_link_is_recovered(engine, monkeypatch):
    with Session(engine) as s:
        sid = _awaiting(s)

    def crash(*_a, **_k):
        raise RuntimeError("process died")

    monkeypatch.setattr(svc, "_link", crash)
    with Session(engine) as s, pytest.raises(RuntimeError):
        svc.post_message(s, ai, sid, "yes")
    monkeypatch.undo()

    with Session(engine) as s:
        conv = svc.get_conversation(s, sid)
        assert conv.state is S.COMPLETED and conv.complaint_id is None  # the broken state
    assert complaint_count(engine) == 1

    # Any later request recovers the ticket instead of failing.
    with Session(engine) as s:
        conv, turn = svc.post_message(s, ai, sid, "what is my ticket?")
        assert turn.ticket is not None
        assert conv.complaint_id is not None
        ticket_id = turn.ticket.ticket_id
    with Session(engine) as s:
        assert s.get(Complaint, svc.get_conversation(s, sid).complaint_id).ticket_id == ticket_id
    assert complaint_count(engine) == 1


def test_get_detail_recovers_lost_link(client, engine, monkeypatch):
    sid = client.post("/api/conversations", json={"message": "Garbage not collected in Koramangala, Bengaluru for 6 days"}).json()["session_id"]
    monkeypatch.setattr(svc, "_link", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("crash")))
    with pytest.raises(RuntimeError):
        client.post(f"/api/conversations/{sid}/messages", json={"text": "yes"})
    monkeypatch.undo()
    detail = client.get(f"/api/conversations/{sid}").json()
    assert detail["state"] == "completed"
    assert detail["ticket"]["simulated"] is True
    assert complaint_count(engine) == 1


def _simulate_claim_without_complaint(engine, sid, age):
    with Session(engine) as s:
        s.execute(update(Conversation).where(Conversation.id == sid)
                  .values(state=S.COMPLETED, updated_at=datetime.now(UTC) - age))
        s.commit()


def test_stale_claim_without_complaint_asks_to_confirm_again(engine):
    with Session(engine) as s:
        sid = _awaiting(s)
    _simulate_claim_without_complaint(engine, sid, timedelta(minutes=5))

    with Session(engine) as s:
        conv, turn = svc.post_message(s, ai, sid, "hello?")
        assert conv.state is S.AWAITING_CONFIRMATION
        reply = turn.reply(conv.language)
        assert "could not be finished last time, so none was created" in reply
        assert turn.question == "Are these details correct?"
    assert complaint_count(engine) == 0
    with Session(engine) as s:
        _, turn = svc.post_message(s, ai, sid, "yes")
        assert turn.ticket is not None
    assert complaint_count(engine) == 1


def test_stale_claim_then_yes_creates_ticket_directly(engine):
    with Session(engine) as s:
        sid = _awaiting(s)
    _simulate_claim_without_complaint(engine, sid, timedelta(minutes=5))
    with Session(engine) as s:
        _, turn = svc.post_message(s, ai, sid, "yes")
        assert turn.ticket is not None
    assert complaint_count(engine) == 1


def test_fresh_claim_in_progress_returns_409(client, engine):
    sid = client.post("/api/conversations", json={"message": "Garbage not collected in Koramangala, Bengaluru for 6 days"}).json()["session_id"]
    _simulate_claim_without_complaint(engine, sid, timedelta(seconds=1))
    res = client.post(f"/api/conversations/{sid}/messages", json={"text": "yes"})
    assert res.status_code == 409
    assert "still being created" in res.json()["detail"]
    assert complaint_count(engine) == 0


def test_existing_complaint_is_reused_if_claim_was_released(engine):
    """Complaint exists for the conversation, but the conversation was put back to awaiting_confirmation."""
    with Session(engine) as s:
        sid = _awaiting(s)
        conv = svc.get_conversation(s, sid)
        payload = ComplaintCreate(category=Category.MUNICIPAL, description="Garbage not collected.",
                                  citizen_name="x", location="Bengaluru")
        existing = create_complaint(s, payload, conversation_id=sid).ticket_id
        assert conv.state is S.AWAITING_CONFIRMATION
    with Session(engine) as s:
        _, turn = svc.post_message(s, ai, sid, "yes")
        assert turn.ticket.ticket_id == existing
    assert complaint_count(engine) == 1


# =============================================================== migration for existing databases


def test_init_db_adds_new_columns_to_an_existing_database(tmp_path):
    url = f"sqlite:///{tmp_path}/old.db"
    eng = create_engine(url)
    SQLModel.metadata.create_all(eng)
    with eng.begin() as conn:  # make it look like a Milestone 2 database
        conn.execute(text("DROP INDEX ix_complaint_conversation_id"))
        conn.execute(text("ALTER TABLE complaint DROP COLUMN conversation_id"))
        conn.execute(text("ALTER TABLE conversation DROP COLUMN pending"))
        conn.execute(text("INSERT INTO complaint (ticket_id, category, description, citizen_name, location, language,"
                          " priority, priority_source, status, created_at, updated_at) VALUES ('SIM-SS-20250101-0001',"
                          " 'MUNICIPAL', 'old row', 'x', 'Pune', 'EN', 'MEDIUM', 'RULES', 'NEW', '2025-01-01', '2025-01-01')"))
    cols = {c["name"] for c in inspect(eng).get_columns("complaint")}
    assert "conversation_id" not in cols

    init_db(eng)
    init_db(eng)  # idempotent

    insp = inspect(eng)
    assert "conversation_id" in {c["name"] for c in insp.get_columns("complaint")}
    assert "pending" in {c["name"] for c in insp.get_columns("conversation")}
    assert any(ix["name"] == "ix_complaint_conversation_id" and ix["unique"] for ix in insp.get_indexes("complaint"))
    with Session(eng) as s:
        assert s.exec(select(Complaint)).one().conversation_id is None  # old data kept
    eng.dispose()
