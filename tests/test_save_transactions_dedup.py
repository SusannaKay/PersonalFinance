import pandas as pd

import db


def _row(date, merchant, amount, account="main", category="groceries"):
    return {
        "date": date,
        "merchant_raw": merchant,
        "merchant_clean": merchant,
        "amount": amount,
        "currency": "EUR",
        "account": account,
        "category": category,
        "source_file": "statement.csv",
    }


def test_two_genuinely_distinct_transactions_with_same_signature_are_both_kept(temp_db):
    df = pd.DataFrame(
        [
            _row("2026-01-10", "Bar Roma", -1.2),
            _row("2026-01-10", "Bar Roma", -1.2),
        ]
    )

    inserted, skipped = db.save_transactions_from_df(df)

    assert inserted == 2
    assert skipped == 0


def test_reimporting_the_same_file_is_still_deduplicated(temp_db):
    df = pd.DataFrame([_row("2026-01-10", "Bar Roma", -1.2)])

    first_inserted, _ = db.save_transactions_from_df(df)
    second_inserted, second_skipped = db.save_transactions_from_df(df)

    assert first_inserted == 1
    assert second_inserted == 0
    assert second_skipped == 1


def test_reimporting_a_batch_with_a_new_extra_occurrence_only_adds_the_new_one(temp_db):
    first_df = pd.DataFrame([_row("2026-01-10", "Bar Roma", -1.2)])
    db.save_transactions_from_df(first_df)

    second_df = pd.DataFrame(
        [
            _row("2026-01-10", "Bar Roma", -1.2),
            _row("2026-01-10", "Bar Roma", -1.2),
        ]
    )
    inserted, skipped = db.save_transactions_from_df(second_df)

    assert inserted == 1
    assert skipped == 1


def test_paypal_placeholder_is_excluded_by_default(temp_db):
    df = pd.DataFrame([_row("2026-01-10", "PayPal", -5.0)])

    inserted, skipped = db.save_transactions_from_df(df)

    assert inserted == 0
    assert skipped == 1


def test_excluded_import_merchants_are_configurable(temp_db):
    db.update_app_settings(excluded_import_merchants=["paypal", "revolut"])
    df = pd.DataFrame(
        [
            _row("2026-01-10", "PayPal", -5.0),
            _row("2026-01-11", "Revolut", -6.0),
            _row("2026-01-12", "Bar Roma", -1.2),
        ]
    )

    inserted, skipped = db.save_transactions_from_df(df)

    assert inserted == 1
    assert skipped == 2


def test_clearing_excluded_import_merchants_lets_paypal_rows_through(temp_db):
    db.update_app_settings(excluded_import_merchants=[])
    df = pd.DataFrame([_row("2026-01-10", "PayPal", -5.0)])

    inserted, skipped = db.save_transactions_from_df(df)

    assert inserted == 1
    assert skipped == 0
