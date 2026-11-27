"""State-machine tests: pure logic, no database."""

from datetime import UTC, datetime

import pytest

from app.ai.mock_provider import MockProvider
from app.domain import Category, ConversationState as S, Language, Priority
from app.engine import fields as F
from app.engine.i18n import STRINGS
from app.engine.state_machine import ConversationEngine, SessionData

NOW = datetime(2025, 11, 27, 12, 0, tzinfo=UTC)  # 17:30 IST


@pytest.fixture()
def engine():
    return ConversationEngine(MockProvider())


def talk(engine, *messages, s=None):
    s = s or SessionData()
    turns = [engine.start(s, messages[0], NOW)]
    for m in messages[1:]:
        turns.append(engine.handle(s, m, NOW))
    return s, turns


def questions_in(turn, lang):
    return turn.reply(lang).count("?")


# ---------------------------------------------------------------- start and category


def test_start_without_message_greets_and_asks_one_question(engine):
    s = SessionData()
    turn = engine.start(s, None, NOW)
    assert s.state is S.INITIAL
    assert turn.question == "What problem would you like to report?"
    assert questions_in(turn, s.language) == 1


def test_brief_example_streetlight_flow(engine):
    s, turns = talk(engine, "Meri gali ki light ek mahine se band hai.", "Vijay Nagar, Indore.")
    assert s.language is Language.HINGLISH
    assert s.category is Category.MUNICIPAL
    # Duration was already given ("ek mahine se") so it is NOT asked again.
    assert turns[0].question == "Yeh problem kis area ya ward mein hai? Shehar ka naam bhi bataiye."
    assert s.state is S.AWAITING_CONFIRMATION
    assert s.fields == {"issue_type": "streetlight", "duration": "1 month", "location": "Vijay Nagar, Indore"}
    reply = turns[1].reply(s.language)
    assert "Main aapki complaint confirm karna chahta hoon:" in reply
    assert "Location: Vijay Nagar, Indore" in reply
    assert turns[1].question == "Kya yeh details sahi hain?"
    assert turns[1].actions == ["confirm", "correct", "cancel"]


def test_unknown_category_asks_and_does_not_guess(engine):
    s, turns = talk(engine, "I have a problem")
    assert s.category is None
    assert s.state is S.COLLECTING and s.current_field == F.ASK_CATEGORY
    assert "cyber fraud" in turns[0].question
    assert [a for a in turns[0].actions if a.startswith("category:")] == [f"category:{c.value}" for c in Category]
    engine.handle(s, "bijli", NOW)
    assert s.category is Category.ELECTRICITY


def test_unclear_category_twice_adds_help(engine):
    s, turns = talk(engine, "Hello", "hmm", "still not sure")
    assert s.category is None
    assert "1, 2, 3 or 4" in turns[2].reply(s.language)


@pytest.mark.parametrize(
    "first,lang",
    [("The street light outside my house is broken", Language.EN),
     ("Street light kharab hai", Language.HINGLISH),
     ("हमारी गली की स्ट्रीट लाइट खराब है", Language.HI)],
)
def test_reply_language_follows_citizen(engine, first, lang):
    s, turns = talk(engine, first)
    assert s.language is lang
    assert turns[0].question == STRINGS["q.location"][lang]


# ---------------------------------------------------------------- one question, memory, skipping


def test_every_collecting_reply_has_exactly_one_question(engine):
    msgs = ["UPI se paise kat gaye, fraud hua hai", "15000", "2 ghante pehle", "skip", "Pune"]
    s, turns = talk(engine, *msgs)
    for turn in turns:
        assert questions_in(turn, s.language) == 1, turn.reply(s.language)


def test_cyber_fraud_asks_fields_in_order_and_remembers(engine):
    s = SessionData()
    asked = []
    for msg in ["UPI se paise kat gaye, fraud hua hai", "15000", "kal raat 9 baje hua", "432198765432", "Pune"]:
        engine.start(s, msg, NOW) if not asked else engine.handle(s, msg, NOW)
        asked.append(s.current_field)
    assert asked == ["amount", "incident_at", "transaction_ref", "city", None]
    assert s.fields["fraud_type"] == "upi_fraud"
    assert s.fields["amount"] == 15000
    assert s.fields["transaction_ref"] == "432198765432"
    assert s.state is S.AWAITING_CONFIRMATION


def test_fields_given_up_front_are_not_asked(engine):
    s, turns = talk(engine, "Garbage not collected in Koramangala, Bengaluru for 6 days")
    assert s.state is S.AWAITING_CONFIRMATION
    assert s.fields == {"issue_type": "garbage", "location": "Koramangala, Bengaluru", "duration": "6 days"}


def test_one_answer_can_fill_several_fields(engine):
    s, _ = talk(engine, "UPI fraud hua", "18,500 rupaye, kal raat 9 baje kat gaye")
    assert s.fields["amount"] == 18500
    assert s.fields["incident_at"]["precision"] == "datetime"
    assert s.current_field == "transaction_ref"


def test_optional_field_is_marked_and_skippable(engine):
    s, turns = talk(engine, "Bijli ka bill galat aaya hai")
    assert s.current_field == "consumer_number"
    assert turns[0].optional is True and turns[0].actions == ["skip"]
    assert "Optional" in turns[0].reply(s.language)
    engine.handle(s, "pata nahi", NOW)
    assert "consumer_number" in s.skipped and s.current_field == "location"


def test_required_field_cannot_be_skipped(engine):
    s, turns = talk(engine, "Meri gali ki light kharab hai", "pata nahi")
    assert s.current_field == "location"
    assert "zaroori" in turns[1].reply(s.language)


def test_only_relevant_fields_are_collected(engine):
    s, _ = talk(engine, "Power cut every evening in Velachery, Chennai for two weeks")
    assert s.state is S.AWAITING_CONFIRMATION
    assert "consumer_number" not in s.fields and "billing_period" not in s.fields


def test_never_asks_for_otp_pin_or_password():
    for key, texts in STRINGS.items():
        if key.startswith("q."):
            for text in texts.values():
                low = text.lower()
                if key != "q.fraud_type":  # lists "OTP call" as a type of fraud; does not ask for one
                    assert "otp" not in low, key
                for word in ("pin", "password", "cvv", "पासवर्ड", "पिन"):
                    assert word not in low, key


# ---------------------------------------------------------------- validation


def test_invalid_amount_reasks(engine):
    s, turns = talk(engine, "UPI fraud hua", "bahut saare")
    assert s.current_field == "amount"
    assert turns[1].error == "invalid_amount"
    assert questions_in(turns[1], s.language) == 1


def test_future_date_rejected(engine):
    s, turns = talk(engine, "UPI fraud hua", "15000", "25/12/2099")
    assert s.current_field == "incident_at" and "incident_at" not in s.fields
    assert turns[2].error == "future_date"


def test_unparseable_date_rejected(engine):
    s, turns = talk(engine, "UPI fraud hua", "15000", "kabhi")
    assert turns[2].error == "invalid_date"


def test_too_large_amount_rejected(engine):
    s, turns = talk(engine, "UPI fraud hua", "500 crore")
    assert turns[1].error == "amount_too_large"


def test_zero_amount_is_valid(engine):
    s, _ = talk(engine, "UPI fraud hua", "koi paisa nahi gaya")
    assert s.fields["amount"] == 0


# ---------------------------------------------------------------- corrections


def test_galat_hai_corrects_previous_answer_while_collecting(engine):
    s, turns = talk(engine, "UPI fraud hua", "5000", "Galat hai")
    assert s.current_field == "amount"
    assert "Amount sahi karte hain" in turns[2].reply(s.language)
    engine.handle(s, "15000", NOW)
    assert s.fields["amount"] == 15000
    assert s.current_field == "incident_at"  # continues where it left off


def test_correction_with_field_and_value(engine):
    s, turns = talk(engine, "Meri gali ki light kharab hai", "Vijay Nagar, Indore", "Location Indore nahi, Bhopal hai")
    assert s.fields["location"] == "Vijay Nagar, Bhopal"
    assert "Update kar diya" in turns[2].reply(s.language)


def test_amount_correction(engine):
    s, _ = talk(engine, "UPI fraud hua", "5000", "kal raat ko hua", "Amount 5000 nahi, 15000 tha")
    assert s.fields["amount"] == 15000
    assert s.current_field == "transaction_ref"


def test_date_correction_without_value_reasks_date(engine):
    s, turns = talk(engine, "UPI fraud hua", "5000", "kal raat 9 baje hua", "Maine date galat batayi")
    assert s.current_field == "incident_at"
    engine.handle(s, "aaj subah 10 baje", NOW)
    assert s.fields["incident_at"]["iso"].startswith("2025-11-27T04:30")


def test_change_my_location_in_english(engine):
    s, _ = talk(engine, "The street light is broken", "MG Road, Pune", "3 days", "change my location to FC Road, Pune")
    assert s.fields["location"] == "FC Road, Pune"
    assert s.state is S.AWAITING_CONFIRMATION


def test_invalid_correction_value_is_rejected(engine):
    s, turns = talk(engine, "UPI fraud hua", "5000", "kal raat ko hua", "Amount 5000 nahi, bahut zyada tha")
    assert s.fields["amount"] == 5000
    assert s.current_field == "amount"
    assert turns[3].error == "invalid_amount"


def test_ambiguous_correction_after_summary_asks_which_detail(engine):
    s, turns = talk(engine, "Meri gali ki light ek mahine se band hai", "Vijay Nagar, Indore", "Galat hai")
    assert s.state is S.REVIEW and s.current_field == F.ASK_WHICH_FIELD
    q = turns[2].question
    assert q.count("?") == 1 and "Location" in q and "Kab se" in q
    engine.handle(s, "location", NOW)
    assert s.current_field == "location"
    engine.handle(s, "Palasia, Indore", NOW)
    assert s.fields["location"] == "Palasia, Indore"
    assert s.state is S.AWAITING_CONFIRMATION
    assert s.fields["duration"] == "1 month"  # untouched answers kept


def test_choose_detail_by_number(engine):
    s, _ = talk(engine, "Meri gali ki light ek mahine se band hai", "Vijay Nagar, Indore", "change", "2")
    assert s.current_field == "location"


def test_value_without_field_name_in_review(engine):
    s, _ = talk(engine, "Meri gali ki light ek mahine se band hai", "Vijay Nagar, Indore", "Galat hai",
                "Vijay Nagar, Bhopal")
    assert s.fields["location"] == "Vijay Nagar, Bhopal"
    assert s.state is S.AWAITING_CONFIRMATION


def test_category_correction_keeps_location_and_reports_dropped(engine):
    s, turns = talk(engine, "Meri gali ki light ek mahine se band hai", "Vijay Nagar, Indore", "category galat hai",
                    "bijli")
    assert s.category is Category.ELECTRICITY
    assert s.fields["location"] == "Vijay Nagar, Indore"
    assert s.fields["duration"] == "1 month"
    assert "issue_type" not in s.fields  # "streetlight" is not an electricity problem type
    assert s.current_field == "issue_type"
    reply = turns[3].reply(s.language)
    assert "category badal kar bijli" in reply
    assert "hata di gayi: Problem" in reply  # dropped fields are announced, not silently discarded


def test_skipped_optional_can_be_filled_by_correction(engine):
    s, _ = talk(engine, "UPI fraud", "5000", "kal raat ko hua", "skip", "Pune",
                "reference galat hai, it is 432198765432")
    assert s.fields["transaction_ref"] == "432198765432"
    assert "transaction_ref" not in s.skipped


# ---------------------------------------------------------------- repeat, confused, cancel, restart


def test_repeat_returns_same_question(engine):
    s, turns = talk(engine, "UPI fraud hua", "repeat karo")
    assert turns[1].question == turns[0].question
    assert s.current_field == "amount"


def test_repeat_in_confirmation_repeats_summary(engine):
    s, turns = talk(engine, "Garbage not collected in Koramangala, Bengaluru for 6 days", "please repeat")
    assert turns[1].summary == turns[0].summary
    assert s.state is S.AWAITING_CONFIRMATION


def test_confused_gives_help_and_same_question(engine):
    s, turns = talk(engine, "UPI fraud hua", "mujhe samajh nahi aaya")
    reply = turns[1].reply(s.language)
    assert "aasaan shabdon" in reply and "15 hazaar" in reply
    assert turns[1].question == turns[0].question


def test_cancel_then_restart(engine):
    s, turns = talk(engine, "UPI fraud hua", "5000", "cancel karo")
    assert s.state is S.CANCELLED
    assert "Koi ticket nahi bana" in turns[2].reply(s.language)
    turn = engine.handle(s, "kuch bhi", NOW)
    assert s.state is S.CANCELLED and turn.actions == ["start_over"]
    engine.handle(s, "shuru se", NOW)
    assert s.state is S.INITIAL and s.fields == {} and s.category is None
    assert s.language is Language.HINGLISH  # language kept


def test_start_over_mid_conversation_says_details_cleared(engine):
    s, turns = talk(engine, "UPI fraud hua", "5000", "start over")
    assert s.state is S.INITIAL
    assert "hata di hain" in turns[2].reply(s.language)


# ---------------------------------------------------------------- confirmation


def test_no_ticket_without_explicit_confirmation(engine):
    s, turns = talk(engine, "Garbage not collected in Koramangala, Bengaluru for 6 days", "ok maybe", "hmm")
    assert not any(t.create_ticket for t in turns)
    assert s.state is S.AWAITING_CONFIRMATION


def test_decline_goes_to_review_not_ticket(engine):
    s, turns = talk(engine, "Garbage not collected in Koramangala, Bengaluru for 6 days", "no")
    assert not turns[1].create_ticket
    assert s.state is S.REVIEW and s.current_field == F.ASK_WHICH_FIELD


def test_yes_while_choosing_detail_returns_to_summary_not_ticket(engine):
    s, turns = talk(engine, "Garbage not collected in Koramangala, Bengaluru for 6 days", "no", "yes")
    assert not turns[2].create_ticket
    assert s.state is S.AWAITING_CONFIRMATION
    assert engine.handle(s, "yes", NOW).create_ticket


@pytest.mark.parametrize("yes", ["haan", "yes", "हाँ", "Haan, sahi hai", "confirm"])
def test_confirmation_requests_ticket(engine, yes):
    s, _ = talk(engine, "Garbage not collected in Koramangala, Bengaluru for 6 days")
    assert engine.handle(s, yes, NOW).create_ticket


def test_ticket_turn_has_disclaimer_and_no_question(engine):
    s, _ = talk(engine, "Meri gali ki light ek mahine se band hai", "Vijay Nagar, Indore")
    turn = engine.ticket_turn(s, "SIM-SS-20251127-0001", Priority.MEDIUM)
    reply = turn.reply(s.language)
    assert s.state is S.COMPLETED
    assert "SIM-SS-20251127-0001" in reply
    assert "This is a simulated ticket created for the Shikayat Saathi demo. Your complaint has NOT been " \
           "submitted to any government department." in reply
    assert "NAHI bheji gayi" in reply
    assert "?" not in reply
    assert turn.ticket.next_steps


# ---------------------------------------------------------------- safety


def test_cyber_fraud_guidance_is_immediate(engine):
    s, turns = talk(engine, "UPI se paise kat gaye, fraud hua hai")
    kinds = [k.value for k, _ in turns[0].safety]
    assert kinds == ["cyber_fraud"]
    reply = turns[0].reply(s.language)
    assert "1930" in reply and "https://cybercrime.gov.in/" in reply
    assert reply.index("1930") < reply.index(turns[0].question)  # before the first question
    assert "freeze nahi kar sakta" in reply  # never claims to freeze money


def test_cyber_guidance_shown_once(engine):
    s, turns = talk(engine, "UPI fraud hua", "paise kat gaye 5000")
    assert turns[1].safety == []


def test_electrical_hazard_guidance_is_immediate(engine):
    s, turns = talk(engine, "हमारी गली में बिजली का नंगा तार लटक रहा है")
    assert [k.value for k, _ in turns[0].safety] == ["hazard"]
    reply = turns[0].reply(s.language)
    assert "112" in reply and "बिजली बिल पर छपा" in reply
    assert "1912" not in reply  # not valid in every state
    assert s.category is Category.ELECTRICITY and s.fields["issue_type"] == "hazard"


def test_hazard_reported_mid_conversation(engine):
    s, turns = talk(engine, "Street light kharab hai", "Vijay Nagar, Indore, aur wahan nanga taar latak raha hai")
    assert [k.value for k, _ in turns[1].safety] == ["hazard"]
    assert s.notes  # kept so the priority rules see it


def test_emergency_guidance(engine):
    s, turns = talk(engine, "My neighbour was injured in an accident because of a pothole")
    kinds = [k.value for k, _ in turns[0].safety]
    assert "emergency" in kinds
    assert "112" in turns[0].reply(s.language)


def test_emergency_guidance_even_before_category_known(engine):
    s, turns = talk(engine, "Someone is bleeding, please help")
    assert s.category is None
    assert "112" in turns[0].reply(s.language)


def test_otp_is_redacted_and_warned(engine):
    s, turns = talk(engine, "Mera OTP 482913 hai, kisi ne call karke maanga aur 9999 rupaye kat gaye")
    assert "482913" not in turns[0].stored_text and "[REDACTED]" in turns[0].stored_text
    assert "482913" not in s.description
    assert [k.value for k, _ in turns[0].safety][0] == "sensitive"


def test_card_number_is_redacted(engine):
    s, turns = talk(engine, "card fraud, my card 4111 1111 1111 1111 was used")
    assert "4111" not in turns[0].stored_text
