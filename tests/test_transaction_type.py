from db import classify_transaction_type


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
