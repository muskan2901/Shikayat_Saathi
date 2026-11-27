from datetime import timedelta

import pytest

from app.domain import Category, Priority, utcnow
from app.services.priority import compute_priority

NOW = utcnow()


@pytest.mark.parametrize(
    "text",
    [
        "There is a live wire hanging near the school gate",
        "Exposed electrical wires on the pole outside my house",
        "The wires are hanging very low after the storm",
        "Open manhole on the main road",
        "The manhole is open since yesterday",
        "Gali mein nanga taar latak raha hai",
        "Bijli ka taar toota hua hai",
        "Sadak par khula manhole hai",
        "Pole se current lag raha hai",
        "हमारी गली में नंगा तार लटक रहा है",
        "सड़क पर खुला मैनहोल है",
        "खंभे में करंट आ रहा है",
    ],
)
@pytest.mark.parametrize("category", [Category.MUNICIPAL, Category.ELECTRICITY])
def test_hazards_are_critical(text, category):
    assert compute_priority(category, text) is Priority.CRITICAL


@pytest.mark.parametrize(
    "text",
    [
        "I was shocked to see my electricity bill",
        "Street light is not working for a month",
        "Wire transfer to my account failed",
        "Garbage has not been collected",
    ],
)
def test_non_hazards_are_not_critical(text):
    assert compute_priority(Category.ELECTRICITY, text) is Priority.MEDIUM


def test_hazard_from_subcategory():
    assert compute_priority(Category.ELECTRICITY, "Please send someone", "live_wire") is Priority.CRITICAL


@pytest.mark.parametrize(
    "hours_ago,expected",
    [(0.5, Priority.HIGH), (23.9, Priority.HIGH), (24, Priority.HIGH), (24.1, Priority.MEDIUM), (120, Priority.MEDIUM)],
)
def test_cyber_fraud_24h_rule(hours_ago, expected):
    incident = NOW - timedelta(hours=hours_ago)
    assert compute_priority(Category.CYBER_FRAUD, "Lost money via UPI", incident_at=incident, reported_at=NOW) is expected


def test_cyber_fraud_unknown_time_is_high():
    assert compute_priority(Category.CYBER_FRAUD, "Lost money via UPI") is Priority.HIGH


@pytest.mark.parametrize(
    "category,expected",
    [(Category.MUNICIPAL, Priority.MEDIUM), (Category.ELECTRICITY, Priority.MEDIUM), (Category.CONSUMER, Priority.LOW)],
)
def test_default_priorities(category, expected):
    assert compute_priority(category, "Ordinary complaint text") is expected


def test_api_applies_rules(make_complaint):
    old = (NOW - timedelta(days=3)).isoformat()
    assert make_complaint(category="cyber_fraud", description="Lost money via UPI scam.", incident_at=old)[
        "priority"
    ] == "medium"
    assert make_complaint(category="cyber_fraud", description="Lost money via UPI scam.")["priority"] == "high"
    assert make_complaint(category="consumer", description="Refund not received yet.")["priority"] == "low"
