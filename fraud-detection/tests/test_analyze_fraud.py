"""End-to-end checks on the sample data. Update these if the sample data changes."""

import pandas as pd

from analyze_fraud import load_inputs, score_transactions


def scored_sample():
    accounts, transactions, chargebacks = load_inputs()
    scored = score_transactions(transactions, accounts)
    scored["is_chargeback"] = scored["transaction_id"].isin(chargebacks["transaction_id"])
    return scored


def test_all_confirmed_fraud_labelled_high():
    scored = scored_sample()
    fraud = scored[scored["is_chargeback"]]
    assert len(fraud) == 8
    assert (fraud["risk_label"] == "high").all(), fraud[["transaction_id", "risk_score"]]


def test_no_genuine_payment_labelled_high():
    scored = scored_sample()
    genuine = scored[~scored["is_chargeback"]]
    assert (genuine["risk_label"] != "high").all(), genuine[["transaction_id", "risk_score"]]


def test_sample_data_has_no_review_flags():
    assert not scored_sample()["needs_review"].any()


def test_unknown_account_flagged_for_review():
    accounts, transactions, _ = load_inputs()
    orphan = transactions.head(1).copy()
    orphan["account_id"] = 9999  # not in accounts.csv
    scored = score_transactions(pd.concat([transactions, orphan]), accounts)
    assert scored[scored["account_id"] == 9999]["needs_review"].all()
