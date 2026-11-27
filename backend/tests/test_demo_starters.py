"""The frontend's demo openers (frontend/src/demo/starters.ts) must be understood by the real engine.

Skipped when the frontend sources are not present (e.g. inside the backend Docker image).
"""

import re
from pathlib import Path

import pytest

STARTERS_TS = Path(__file__).resolve().parents[2] / "frontend" / "src" / "demo" / "starters.ts"
pytestmark = pytest.mark.skipif(not STARTERS_TS.exists(), reason="frontend sources not available")

EXPECTED = {
    "streetlight": ("municipal", "streetlight", "location"),
    "electricity_bill": ("electricity", "billing", "consumer_number"),
    "upi_fraud": ("cyber_fraud", "upi_fraud", "incident_at"),
    "waterlogging": ("municipal", "waterlogging", "location"),
}


def load_starters() -> dict[str, dict[str, str]]:
    src = STARTERS_TS.read_text(encoding="utf-8")
    out = {}
    for block in re.finditer(r'id: "(\w+)".*?text: \{(.*?)\}', src, re.S):
        out[block.group(1)] = dict(re.findall(r'(en|hi|hinglish): "([^"]+)"', block.group(2)))
    return out


def test_all_starters_present():
    starters = load_starters()
    assert set(starters) == set(EXPECTED)
    assert all(set(v) == {"en", "hi", "hinglish"} for v in starters.values())


@pytest.mark.parametrize("starter_id", list(EXPECTED))
@pytest.mark.parametrize("lang", ["en", "hi", "hinglish"])
def test_starter_opens_a_real_conversation(client, starter_id, lang):
    category, subtype, next_field = EXPECTED[starter_id]
    text = load_starters()[starter_id][lang]
    res = client.post("/api/conversations", json={"message": text, "language": lang})
    assert res.status_code == 201
    turn = res.json()
    assert turn["category"] == category
    assert turn["language"] == lang
    assert turn["current_field"] == next_field
    assert turn["reply"].count("?") == 1
    if starter_id == "upi_fraud":
        assert [n["kind"] for n in turn["safety_notices"]] == ["cyber_fraud"]


@pytest.mark.parametrize(
    "action_text,intent",
    [("yes", "confirm"), ("change", "correct"), ("skip", "skip"), ("start over", "restart"),
     ("yesterday", None), ("tomorrow", None)],
)
def test_frontend_action_phrases_mean_what_the_ui_says(action_text, intent):
    """frontend/src/api/client.ts ACTION_MESSAGES sends these phrases for buttons."""
    from app.ai.mock_provider import MockProvider

    ai = MockProvider()
    if intent:
        assert ai.detect_intent(action_text).value == intent
    else:
        assert ai.resolve_relative_day(action_text) == ("past" if action_text == "yesterday" else "future")


@pytest.mark.parametrize("phrase,category", [("municipal", "municipal"), ("electricity", "electricity"),
                                             ("cyber fraud", "cyber_fraud"), ("consumer", "consumer")])
def test_category_button_phrases(phrase, category):
    from app.ai.mock_provider import MockProvider

    assert MockProvider().classify(phrase, answering_category_question=True).category.value == category


def test_history_messages_carry_actions_and_safety(client):
    sid = client.post("/api/conversations", json={"message": load_starters()["upi_fraud"]["hinglish"],
                                                  "language": "hinglish"}).json()["session_id"]
    client.post(f"/api/conversations/{sid}/messages", json={"text": "2 ghante pehle"})
    detail = client.get(f"/api/conversations/{sid}").json()
    first_reply = detail["messages"][1]
    assert first_reply["safety_notices"][0]["kind"] == "cyber_fraud"
    assert first_reply["question"]
    last = detail["messages"][-1]
    assert last["actions"] == [{"id": "skip", "label": "Skip karo"}]
    assert detail["messages"][0]["actions"] == []  # citizen messages carry none
