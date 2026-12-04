import math

import pytest

from risk_rules import SCORING_FIELDS, label_risk, needs_review, score_transaction


def clean_tx(**changes):
    """A low-risk domestic grocery payment that scores 0, with optional changes."""
    tx = {
        "device_risk_score": 10,
        "is_international": 0,
        "amount_usd": 50.0,
        "velocity_24h": 1,
        "failed_logins_24h": 0,
        "prior_chargebacks": 0,
        "merchant_category": "grocery",
        "ip_country": "US",
        "country": "US",
    }
    tx.update(changes)
    return tx


# --- Existing tests (kept) ---------------------------------------------------


def test_label_risk_thresholds():
    assert label_risk(10) == "low"
    assert label_risk(35) == "medium"
    assert label_risk(75) == "high"


def test_large_amount_adds_risk():
    tx = {
        "device_risk_score": 10,
        "is_international": 0,
        "amount_usd": 1200,
        "velocity_24h": 1,
        "failed_logins_24h": 0,
        "prior_chargebacks": 0,
    }
    assert score_transaction(tx) >= 25


# --- 1. Each rule, one at a time ----------------------------------------------


def test_clean_transaction_scores_zero():
    assert score_transaction(clean_tx()) == 0


@pytest.mark.parametrize(
    "field, value, expected",
    [
        ("device_risk_score", 39, 0),
        ("device_risk_score", 40, 10),
        ("device_risk_score", 69, 10),
        ("device_risk_score", 70, 25),
        ("is_international", 0, 0),
        ("is_international", 1, 15),
        ("amount_usd", 499.99, 0),
        ("amount_usd", 500, 10),
        ("amount_usd", 999.99, 10),
        ("amount_usd", 1000, 25),
        ("velocity_24h", 2, 0),
        ("velocity_24h", 3, 5),
        ("velocity_24h", 5, 5),
        ("velocity_24h", 6, 20),
        ("failed_logins_24h", 1, 0),
        ("failed_logins_24h", 2, 10),
        ("failed_logins_24h", 4, 10),
        ("failed_logins_24h", 5, 20),
        ("prior_chargebacks", 0, 0),
        ("prior_chargebacks", 1, 5),
        ("prior_chargebacks", 2, 20),
        ("prior_chargebacks", 3, 20),
        ("merchant_category", "gift_cards", 15),
        ("merchant_category", "crypto", 15),
        ("merchant_category", "grocery", 0),
        ("merchant_category", "electronics", 0),
        ("ip_country", "US", 0),
        ("ip_country", "RU", 15),
    ],
)
def test_single_rule_points(field, value, expected):
    assert score_transaction(clean_tx(**{field: value})) == expected


# --- 2. Worse never scores lower ----------------------------------------------


@pytest.mark.parametrize(
    "field, rising_values",
    [
        ("device_risk_score", [0, 39, 40, 69, 70, 100]),
        ("is_international", [0, 1]),
        ("amount_usd", [0, 499.99, 500, 999.99, 1000, 5000]),
        ("velocity_24h", [0, 2, 3, 5, 6, 20]),
        ("failed_logins_24h", [0, 1, 2, 4, 5, 20]),
        ("prior_chargebacks", [0, 1, 2, 5]),
    ],
)
def test_riskier_values_never_score_lower(field, rising_values):
    scores = [score_transaction(clean_tx(**{field: v})) for v in rising_values]
    assert scores == sorted(scores), f"{field} scores went down: {scores}"
    assert scores[-1] > scores[0], f"{field} never adds risk: {scores}"


# --- 3. Rules add up and stay in range ----------------------------------------


def test_points_add_up():
    tx = clean_tx(is_international=1, merchant_category="crypto")
    assert score_transaction(tx) == 15 + 15


def test_score_capped_at_100():
    worst = clean_tx(
        device_risk_score=99,
        is_international=1,
        amount_usd=5000,
        velocity_24h=15,
        failed_logins_24h=10,
        prior_chargebacks=4,
        merchant_category="gift_cards",
        ip_country="RU",
    )
    assert score_transaction(worst) == 100


def test_score_never_below_zero():
    assert score_transaction(clean_tx(amount_usd=0, device_risk_score=0)) >= 0


# --- 4. Risk labels at their exact edges --------------------------------------


@pytest.mark.parametrize(
    "score, label",
    [(0, "low"), (29, "low"), (30, "medium"), (59, "medium"), (60, "high"), (100, "high")],
)
def test_label_edges(score, label):
    assert label_risk(score) == label


# --- 5. Blank data is flagged for review --------------------------------------


def test_complete_transaction_not_flagged():
    assert needs_review(clean_tx()) is False


@pytest.mark.parametrize("blank", [None, math.nan, ""], ids=["none", "nan", "empty_text"])
@pytest.mark.parametrize("field", SCORING_FIELDS)
def test_blank_field_flagged_and_adds_no_points(field, blank):
    tx = clean_tx(**{field: blank})
    assert needs_review(tx) is True
    assert score_transaction(tx) == 0


@pytest.mark.parametrize("field", SCORING_FIELDS)
def test_missing_field_flagged(field):
    tx = clean_tx()
    del tx[field]
    assert needs_review(tx) is True
    assert score_transaction(tx) == 0


@pytest.mark.parametrize("field", ["country", "ip_country"])
def test_blank_country_does_not_count_as_mismatch(field):
    tx = clean_tx(**{field: math.nan})
    assert score_transaction(tx) == 0


# --- 6. Realistic profiles ------------------------------------------------------


def test_typical_fraud_scores_high():
    fraud = clean_tx(
        device_risk_score=80,
        is_international=1,
        amount_usd=150,
        velocity_24h=7,
        failed_logins_24h=5,
        merchant_category="gift_cards",
    )
    assert label_risk(score_transaction(fraud)) == "high"


def test_typical_genuine_payment_scores_low():
    genuine = clean_tx(device_risk_score=15, amount_usd=120, merchant_category="home_goods")
    assert label_risk(score_transaction(genuine)) == "low"


# --- 7. The answer column is never used for scoring ---------------------------


def test_chargeback_outcome_does_not_affect_score():
    tx = clean_tx(device_risk_score=50, amount_usd=700)
    without_fraud = score_transaction({**tx, "chargeback_within_60d": 0})
    with_fraud = score_transaction({**tx, "chargeback_within_60d": 1})
    assert without_fraud == with_fraud
