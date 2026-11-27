from datetime import UTC, datetime

import pytest

from app.ai.base import Intent
from app.ai.mock_provider import MockProvider
from app.domain import Category, Language

ai = MockProvider()
NOW = datetime(2025, 11, 27, 12, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    "text,category",
    [
        # Examples from the brief
        ("Street light kharab hai", Category.MUNICIPAL),
        ("Gali mein paani bhar gaya hai", Category.MUNICIPAL),
        ("Bijli ka bill galat aaya hai", Category.ELECTRICITY),
        ("UPI se paise kat gaye, fraud hua hai", Category.CYBER_FRAUD),
        ("Product defective nikla", Category.CONSUMER),
        # English
        ("Garbage has not been collected for a week", Category.MUNICIPAL),
        ("There is an open manhole on our road", Category.MUNICIPAL),
        ("Power cut every evening for two weeks", Category.ELECTRICITY),
        ("Someone hacked my account and money was debited", Category.CYBER_FRAUD),
        ("The seller is refusing my refund", Category.CONSUMER),
        # Hindi
        ("हमारी गली में कूड़ा नहीं उठाया गया", Category.MUNICIPAL),
        ("बिजली का बिल बहुत ज्यादा आया है", Category.ELECTRICITY),
        ("किसी ने OTP लेकर ठगी कर ली", Category.CYBER_FRAUD),
        ("दुकानदार वारंटी में रिपेयर से मना कर रहा है", Category.CONSUMER),
        # Hinglish
        ("Meri gali ki light ek mahine se band hai", Category.MUNICIPAL),
        ("Hamare ghar ki light nahi aa rahi 2 din se", Category.ELECTRICITY),
        ("Mere account se 5000 rupaye kat gaye", Category.CYBER_FRAUD),
        ("Online order ka paisa wapas nahi aaya", Category.CONSUMER),
    ],
)
def test_classify(text, category):
    result = ai.classify(text)
    assert result.category is category, result.scores


@pytest.mark.parametrize(
    "text",
    ["Hello", "I have a problem", "Mujhe madad chahiye", "मेरी समस्या है", "Mera phone kharab hai"],
)
def test_classify_unclear_returns_none(text):
    assert ai.classify(text).category is None


@pytest.mark.parametrize(
    "answer,category",
    [("bijli", Category.ELECTRICITY), ("2", Category.ELECTRICITY), ("fraud", Category.CYBER_FRAUD),
     ("consumer", Category.CONSUMER), ("nagar nigam", Category.MUNICIPAL), ("उपभोक्ता", Category.CONSUMER)],
)
def test_classify_category_answer(answer, category):
    assert ai.classify(answer, answering_category_question=True).category is category


@pytest.mark.parametrize(
    "text,lang",
    [
        ("The streetlight is broken", Language.EN),
        ("Street light kharab hai", Language.HINGLISH),
        ("Product defective nikla", Language.HINGLISH),
        ("बिजली का बिल गलत है", Language.HI),
        ("मेरे account से पैसे कट गए", Language.HI),
    ],
)
def test_detect_language(text, lang):
    assert ai.detect_language(text) is lang


@pytest.mark.parametrize(
    "text,intent",
    [
        ("haan", Intent.CONFIRM), ("Haan, sahi hai", Intent.CONFIRM), ("yes", Intent.CONFIRM),
        ("हाँ", Intent.CONFIRM), ("confirm karo", Intent.CONFIRM), ("correct", Intent.CONFIRM),
        ("nahi", Intent.DENY), ("no", Intent.DENY), ("नहीं", Intent.DENY),
        ("Galat hai", Intent.CORRECT), ("change my answer", Intent.CORRECT), ("Maine date galat batayi", Intent.CORRECT),
        ("Location Indore nahi, Bhopal hai", Intent.CORRECT), ("Amount 5000 nahi, 15000 tha", Intent.CORRECT),
        ("change my location", Intent.CORRECT), ("amount is wrong", Intent.CORRECT),
        ("cancel karo", Intent.CANCEL), ("cancel", Intent.CANCEL), ("रद्द करो", Intent.CANCEL),
        ("start over", Intent.RESTART), ("shuru se karte hain", Intent.RESTART),
        ("repeat karo", Intent.REPEAT), ("please repeat", Intent.REPEAT), ("dobara boliye", Intent.REPEAT),
        ("mujhe samajh nahi aaya", Intent.CONFUSED), ("I don't understand", Intent.CONFUSED),
        ("skip", Intent.SKIP), ("pata nahi", Intent.SKIP), ("mere paas nahi hai", Intent.SKIP),
        ("Vijay Nagar, Indore", Intent.NONE), ("15000", Intent.NONE),
        # Must NOT be read as cancel/correct
        ("light band hai", Intent.NONE), ("my order was cancelled and refund not received", Intent.NONE),
    ],
)
def test_detect_intent(text, intent):
    assert ai.detect_intent(text) is intent


@pytest.mark.parametrize(
    "text,target,old,new",
    [
        ("Location Indore nahi, Bhopal hai", "location", "Indore", "Bhopal"),
        ("Amount 5000 nahi, 15000 tha", "amount", "5000", "15000"),
        ("change my location to Bhopal", "location", None, "Bhopal"),
        ("Maine date galat batayi", "date", None, None),
        ("amount is wrong", "amount", None, None),
        ("Galat hai", None, None, None),
        ("जगह इंदौर नहीं, भोपाल है", "location", "इंदौर", "भोपाल"),
        ("the amount is wrong, it is 15000", "amount", None, "15000"),
        ("change my answer", None, None, None),
    ],
)
def test_parse_correction(text, target, old, new):
    c = ai.parse_correction(text)
    assert (c.target, c.old, c.new) == (target, old, new)


def test_extract_skips_uncertain_values():
    got = ai.extract("Meri gali ki light ek mahine se band hai", Category.MUNICIPAL, NOW)
    assert got == {"issue_type": "streetlight", "duration": "1 month"}  # no location guessed
    got = ai.extract("UPI se paise kat gaye, fraud hua hai", Category.CYBER_FRAUD, NOW)
    assert got == {"fraud_type": "upi_fraud"}  # no amount or time guessed


def test_extract_full_sentence():
    got = ai.extract(
        "Kothrud, Pune mein 3 ghante pehle QR scan karte hi 18,500 rupaye kat gaye", Category.CYBER_FRAUD, NOW
    )
    assert got["fraud_type"] == "upi_fraud"
    assert got["amount"] == 18500
    assert got["city"] == "Pune"
    assert got["incident_at"]["precision"] == "datetime"
