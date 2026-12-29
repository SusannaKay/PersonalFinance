import pandas as pd

import db
from db import classify_transaction_type, own_transfer_keywords


def test_negative_amount_is_expense_by_default():
    assert classify_transaction_type(-12.5, merchant_clean="Coffee shop") == "expense"


def test_positive_salary_like_amount_is_income():
    assert classify_transaction_type(1200, merchant_clean="Pagamento da cliente") == "income"


def test_positive_revolut_self_transfer_is_transfer_not_income():
    assert (
        classify_transaction_type(
            500,
            merchant_clean="BON.DA MARIO ROSSI INVIATO DA REVOLUT CONTO RISPARMI",
        )
        == "transfer"
    )


def test_positive_refund_is_refund_not_income():
    assert classify_transaction_type(42, merchant_clean="Rimborso spese viaggio") == "refund"


def test_transfers_between_own_accounts_need_the_account_holder():
    text = "Bonif. vs. favore - bon.da Mario Rossi"
    assert classify_transaction_type(300, merchant_raw=text) == "income"
    keywords = own_transfer_keywords("  Mario   Rossi ")
    assert classify_transaction_type(300, merchant_raw=text, own_keywords=keywords) == "transfer"
    assert classify_transaction_type(300, merchant_raw="bon.da Anna Bianchi", own_keywords=keywords) == "income"
    assert own_transfer_keywords(" ") == set()


def test_import_uses_the_account_holder_setting(temp_db):
    db.update_app_settings(account_holder=" Mario  Rossi ")
    assert db.get_app_settings()["account_holder"] == "Mario Rossi"
    row = {
        "date": "2026-08-03", "merchant_raw": "BON.DA MARIO ROSSI", "merchant_clean": "Bon.Da Mario Rossi",
        "amount": 300, "currency": "EUR", "account": None, "category": "unknown", "source_file": "a.csv",
    }
    db.save_transactions_from_df(pd.DataFrame([row, {**row, "merchant_raw": "BON.DA ANNA BIANCHI", "merchant_clean": "Bon.Da Anna Bianchi"}]))
    conn = db.get_connection()
    kinds = dict(conn.execute("SELECT merchant_clean, transaction_type FROM transactions").fetchall())
    conn.close()
    assert kinds == {"Bon.Da Mario Rossi": "transfer", "Bon.Da Anna Bianchi": "income"}
