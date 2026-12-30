"""Transfers between own accounts are neither income nor spending, on every page."""
import db
from analytics import compute_monthly_summary
from fastapi.testclient import TestClient
from src.api import app
from src.spending_analysis import analyze_month

ROWS = [
    ("2026-08-01", "Stipendio", 1000, "work", "income"),
    ("2026-08-02", "Revolut", 500, "work", "transfer"),
    ("2026-08-03", "Rimborso", 40, "shopping", "refund"),
    ("2026-08-04", "Mercato", -70, "groceries", "expense"),
    ("2026-08-05", "Mario Rossi inviato", -200, "unknown", "expense"),
    ("2026-08-06", "Giroconto", -100, "unknown", "expense"),
    ("2026-08-07", "Trasferimento affitto", -400, "housing", "expense"),
    ("2026-08-08", "Fondo", -150, "investments", "expense"),
    ("2026-08-09", "Bar", -10, "unknown", "expense"),
]


def fill(holder="Mario Rossi", rows=ROWS):
    db.update_app_settings(account_holder=holder)
    conn = db.get_connection()
    try:
        conn.executemany(
            "INSERT INTO transactions (date, merchant_raw, merchant_clean, amount, category_id, transaction_type, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)",
            [(day, name, name, amount, category, kind) for day, name, amount, category, kind in rows],
        )
        conn.commit()
    finally:
        conn.close()


def summary():
    conn = db.get_connection()
    try:
        return compute_monthly_summary(conn, 2026, 8)
    finally:
        conn.close()


def test_transfers_and_savings_are_not_spending(temp_db):
    fill()
    result = summary()

    assert result["total_income"] == 1000
    assert result["total_expenses"] == -480  # 70 + 400 + 10
    assert result["net"] == 520
    assert result["spending_days"] == 3
    assert {row["category_id"]: row["amount_sum"] for row in result["by_category"]} == {
        "work": 1000,
        "shopping": 40,
        "groceries": -70,
        "housing": -400,
        "unknown": -10,
    }
    daily = {item["date"]: item["amount"] for item in result["daily_net"]}
    assert [daily[f"2026-08-0{day}"] for day in range(1, 10)] == [1000, 0, 0, -70, 0, 0, -400, 0, -10]
    assert result["excluded"]["transfers_count"] == 2
    assert result["excluded"]["transfers_total"] == 300
    assert [item["merchant"] for item in result["excluded"]["transfers"]] == ["Mario Rossi inviato", "Giroconto"]
    assert result["excluded"]["saved_total"] == 150


def test_dashboard_and_analysis_agree(temp_db):
    fill()
    conn = db.get_connection()
    try:
        analysis = analyze_month(conn, 2026, 8)["summary"]
    finally:
        conn.close()
    result = summary()
    assert (analysis["spent"], analysis["income"]) == (-result["total_expenses"], result["total_income"])


def test_the_name_applies_to_movements_already_imported(temp_db):
    rows = [("2026-08-01", "Bon.da Mario Rossi", 300, "unknown", "income"), ROWS[4]]
    fill(holder="", rows=rows)
    assert (summary()["total_income"], summary()["total_expenses"]) == (300, -200)
    db.update_app_settings(account_holder="Mario Rossi")
    assert (summary()["total_income"], summary()["total_expenses"]) == (0, 0)


def test_a_confirmed_recurring_cost_is_always_spending(temp_db):
    fill()
    db.upsert_recurring_rule(merchant_clean="Giroconto", status="confirmed", expected_amount=100)
    assert summary()["total_expenses"] == -580


def test_budgets_and_fixed_costs_leave_transfers_out(temp_db):
    fill()
    db.upsert_category_budget(2026, 8, "unknown", 100)
    db.upsert_category_budget(2026, 8, "investments", 200)
    budgets = {row["category_id"]: row["actual"] for row in db.get_monthly_budgets_with_actuals(2026, 8)}
    assert budgets == {"unknown": 10, "investments": 150}

    db.upsert_recurring_rule(merchant_clean="Fondo", status="confirmed", expected_amount=150)
    breakdown = db.get_fixed_variable_breakdown(2026, 8)
    assert (breakdown["fixed_paid"], breakdown["variable_spent"], breakdown["unpaid_expected"]) == (150, 480, 0)


def test_lists_and_details_follow_the_same_rule(temp_db):
    fill()
    client = TestClient(app)
    listed = client.get("/transactions?year=2026&month=8").json()["transactions"]
    assert [row["transaction_type"] for row in listed] == [
        "income", "transfer", "refund", "expense", "transfer", "transfer", "expense", "saved", "expense",
    ]
    day = client.get("/transactions/by-date?date=2026-08-05").json()
    assert (day["total_expenses"], len(day["transactions"])) == (0, 1)
    for page in ("category-merchants", "category-transactions"):
        detail = client.get(f"/summary/monthly/{page}?year=2026&month=8&category_id=unknown").json()
        names = [row["merchant_clean"] for row in detail.get("merchants") or detail["transactions"]]
        assert names == ["Bar"]
