from __future__ import annotations

import math
from typing import Dict, List

# Merchant categories with a known high fraud risk (easy to resell or hard to reverse).
RISKY_MERCHANT_CATEGORIES = {"gift_cards", "crypto"}

# Fields the score depends on. A blank value in any of them means the score
# may be understated, so the transaction is flagged for manual review.
SCORING_FIELDS = [
    "device_risk_score",
    "is_international",
    "amount_usd",
    "velocity_24h",
    "failed_logins_24h",
    "prior_chargebacks",
    "merchant_category",
    "ip_country",
    "country",
]


def _is_blank(value) -> bool:
    """True when a value is missing (None, NaN or empty text)."""
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    if isinstance(value, str) and value.strip() == "":
        return True
    return False


def missing_fields(tx: Dict) -> List[str]:
    """Return the scoring fields that are blank for this transaction."""
    return [field for field in SCORING_FIELDS if _is_blank(tx.get(field))]


def needs_review(tx: Dict) -> bool:
    """Flag a transaction for manual review when any scoring input is blank."""
    return len(missing_fields(tx)) > 0


def score_transaction(tx: Dict) -> int:
    """Return a simple fraud risk score from 0 to 100.

    Blank inputs add no points; use needs_review() to flag those transactions.
    """
    score = 0
    blank = set(missing_fields(tx))

    # High-risk devices add risk.
    if "device_risk_score" not in blank:
        if tx["device_risk_score"] >= 70:
            score += 25
        elif tx["device_risk_score"] >= 40:
            score += 10

    # International transactions add risk.
    if "is_international" not in blank and tx["is_international"] == 1:
        score += 15

    # High purchase amounts add risk.
    if "amount_usd" not in blank:
        if tx["amount_usd"] >= 1000:
            score += 25
        elif tx["amount_usd"] >= 500:
            score += 10

    # Many transactions in 24 hours (high velocity) add risk.
    if "velocity_24h" not in blank:
        if tx["velocity_24h"] >= 6:
            score += 20
        elif tx["velocity_24h"] >= 3:
            score += 5

    # Recent login failures can signal account takeover.
    if "failed_logins_24h" not in blank:
        if tx["failed_logins_24h"] >= 5:
            score += 20
        elif tx["failed_logins_24h"] >= 2:
            score += 10

    # A history of chargebacks adds risk.
    if "prior_chargebacks" not in blank:
        if tx["prior_chargebacks"] >= 2:
            score += 20
        elif tx["prior_chargebacks"] == 1:
            score += 5

    # Risky merchant categories add risk.
    if "merchant_category" not in blank and tx["merchant_category"] in RISKY_MERCHANT_CATEGORIES:
        score += 15

    # Payment made from a different country than the account's home country.
    if "ip_country" not in blank and "country" not in blank:
        if tx["ip_country"] != tx["country"]:
            score += 15

    return max(0, min(score, 100))


def label_risk(score: int) -> str:
    if score >= 60:
        return "high"
    if score >= 30:
        return "medium"
    return "low"
