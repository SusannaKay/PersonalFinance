"""I valori attesi sono calcolati a mano dai movimenti scritti nel test."""
from datetime import date


import db
from src.spending_analysis import analyze_month


def add(rows):
    conn = db.get_connection()
    try:
        conn.executemany(
            """
            INSERT INTO transactions (
                date, merchant_raw, merchant_clean, amount, category_id, transaction_type, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            """,
            [(day, name, name, amount, category, kind) for day, name, amount, category, kind in rows],
        )
        conn.commit()
    finally:
        conn.close()


def run(year, month, today):
    conn = db.get_connection()
    try:
        return analyze_month(conn, year, month, today=today)
    finally:
        conn.close()


def expense(day, name, amount, category):
    return (day, name, -amount, category, "expense")


def income(day, amount, name="Stipendio"):
    return (day, name, amount, "work", "income")


def three_months_and_a_half():
    """Tre mesi interi (maggio-luglio) e agosto fermo al giorno 15."""
    rows = []
    for month in ("05", "06", "07"):
        rows += [
            income(f"2026-{month}-01", 1500.0),
            expense(f"2026-{month}-02", "Musica", 10.0, "subscriptions"),
            expense(f"2026-{month}-20", "Palestra", 30.0, "health"),
            expense(f"2026-{month}-10", "Market", 100.0, "groceries"),
            expense(f"2026-{month}-25", "Market", 60.0, "groceries"),
            expense(f"2026-{month}-11", "Bar", 5.0, "entertainment"),
            expense(f"2026-{month}-31" if month != "06" else "2026-06-30", "Bar", 5.0, "entertainment"),
        ]
    rows += [
        income("2026-08-01", 1500.0),
        expense("2026-08-02", "Musica", 12.0, "subscriptions"),
        expense("2026-08-10", "Market", 150.0, "groceries"),
        expense("2026-08-15", "Scarpe", 80.0, "shopping"),
    ]
    return rows


def test_summary_excludes_transfers_refunds_and_savings(temp_db):
    add(
        [
            income("2026-08-01", 2000.0),
            ("2026-08-02", "Rimborso Negozio", 50.0, "shopping", "refund"),
            ("2026-08-03", "Giroconto in entrata", 300.0, "unknown", "transfer"),
            expense("2026-08-04", "Giroconto Conto Deposito", 400.0, "unknown"),
            expense("2026-08-05", "Fondo", 200.0, "investments"),
            expense("2026-08-06", "Market", 500.0, "groceries"),
            expense("2026-08-07", "Trasferimento affitto", 600.0, "housing"),
            expense("2026-09-01", "Market", 1.0, "groceries"),
        ]
    )
    result = run(2026, 8, date(2026, 9, 2))
    summary = result["summary"]

    assert (summary["income"], summary["spent"], summary["left"]) == (2000.0, 1100.0, 900.0)
    assert summary["rate"] == 0.45
    assert summary["set_aside"] == 200.0
    assert result["cleanup"]["transfers_total"] == 400.0
    assert result["cleanup"]["refunds_total"] == 50.0


def test_open_month_is_compared_on_the_same_days_only(temp_db):
    add(three_months_and_a_half())
    result = run(2026, 8, date(2026, 8, 20))

    assert result["coverage"]["covered_day"] == 15
    assert result["coverage"]["complete"] is False
    assert result["baseline_months"] == ["2026-05", "2026-06", "2026-07"]
    # Fino al 15: 10 + 100 + 5 in ciascuno dei tre mesi.
    assert result["summary"]["average_spent"] == 115.0
    groceries = next(row for row in result["categories"] if row["category_id"] == "groceries")
    assert (groceries["spent"], groceries["average"], groceries["delta"]) == (150.0, 100.0, 50.0)
    assert groceries["change"] == 0.5
    assert groceries["drivers"][0]["merchant"] == "Market"


def test_recurring_costs_price_change_and_due_items(temp_db):
    add(three_months_and_a_half())
    recurring = {row["merchant"]: row for row in run(2026, 8, date(2026, 8, 20))["recurring"]}

    assert set(recurring) == {"Musica", "Palestra"}  # il supermercato non è una ricorrenza
    assert recurring["Musica"]["annual_cost"] == 144.0
    assert recurring["Musica"]["price_change"] == {"from": 10.0, "to": 12.0, "since": "2026-08-02"}
    assert recurring["Palestra"]["annual_cost"] == 360.0
    assert recurring["Palestra"]["due_this_month"] is True


def test_price_change_is_still_visible_after_two_new_charges(temp_db):
    prices = [("05", 10.0), ("06", 10.0), ("07", 12.0), ("08", 12.0)]
    add([expense(f"2026-{month}-02", "Musica", price, "subscriptions") for month, price in prices])
    recurring = run(2026, 8, date(2026, 8, 20))["recurring"]
    assert recurring[0]["price_change"] == {"from": 10.0, "to": 12.0, "since": "2026-07-02"}


def test_forecast_adds_due_recurring_and_usual_remaining_days(temp_db):
    add(three_months_and_a_half())
    forecast = run(2026, 8, date(2026, 8, 20))["forecast"]

    # Speso 12+150+80=242; Palestra attesa 30; dopo il 15 di solito 60+5=65.
    assert forecast["spent_so_far"] == 242.0
    assert forecast["recurring_due"] == [{"merchant": "Palestra", "amount": 30.0}]
    assert forecast["variable_after_average"] == 65.0
    assert forecast["expected"] == 337.0
    assert (forecast["low"], forecast["high"]) == (337.0, 337.0)
    assert forecast["left_if_income_stops"] == 1163.0


def test_closed_month_has_no_forecast(temp_db):
    add(three_months_and_a_half())
    result = run(2026, 7, date(2026, 8, 20))
    assert result["coverage"]["complete"] is True
    assert result["forecast"] is None


def test_small_purchases_and_simulator_leave_recurring_out(temp_db):
    add(three_months_and_a_half())
    result = run(2026, 8, date(2026, 8, 20))

    assert result["small_purchases"]["average_month"] == 10.0  # due caffè da 5, non l'abbonamento
    assert result["small_purchases"]["annual_estimate"] == 120.0
    simulator = {row["category_id"]: row["monthly"] for row in result["simulator"]["categories"]}
    assert simulator == {"groceries": 160.0, "entertainment": 10.0}
    # Media dei mesi interi: 1500 - (10 + 30 + 160 + 10).
    assert result["simulator"]["average_left"] == 1290.0


def test_rules_confirm_and_ignore_recurring(temp_db):
    add(three_months_and_a_half())
    db.upsert_recurring_rule("Palestra", status="ignored")
    db.upsert_recurring_rule(
        "Assicurazione", expected_amount=480.0, category_id="car", interval_months=12
    )
    recurring = {row["merchant"]: row for row in run(2026, 8, date(2026, 8, 20))["recurring"]}

    assert set(recurring) == {"Musica", "Assicurazione"}
    assert recurring["Assicurazione"]["annual_cost"] == 480.0
    assert recurring["Assicurazione"]["due_this_month"] is False


def test_stopped_subscription_is_not_active(temp_db):
    rows = [expense(f"2026-0{month}-05", "Vecchia rivista", 9.0, "subscriptions") for month in (1, 2, 3)]
    add(rows + [expense("2026-08-05", "Market", 20.0, "groceries")])
    recurring = run(2026, 8, date(2026, 8, 6))["recurring"]
    assert [(row["merchant"], row["active"]) for row in recurring] == [("Vecchia rivista", False)]


def test_missing_months_are_not_counted_as_zero(temp_db):
    add(
        [
            expense("2026-05-01", "Market", 100.0, "groceries"),
            expense("2026-07-10", "Market", 200.0, "groceries"),
            expense("2026-08-10", "Market", 150.0, "groceries"),
            expense("2026-09-01", "Market", 1.0, "groceries"),
        ]
    )
    result = run(2026, 8, date(2026, 9, 2))
    assert result["baseline_months"] == ["2026-05", "2026-07"]
    assert result["summary"]["average_spent"] == 150.0


def test_first_month_and_empty_month(temp_db):
    assert run(2026, 8, date(2026, 8, 20)) == {"year": 2026, "month": 8, "has_data": False}
    add([expense("2026-08-10", "Market", 150.0, "groceries")])
    result = run(2026, 8, date(2026, 8, 20))
    assert result["baseline_months"] == []
    assert result["summary"]["average_spent"] is None
    assert result["summary"]["rate"] is None
    assert result["forecast"] is None
    assert run(2026, 9, date(2026, 9, 20))["has_data"] is False


def test_endpoint_and_money_coach_removed(temp_db):
    from fastapi.testclient import TestClient

    from src.api import app

    client = TestClient(app)
    assert client.get("/analysis/monthly?year=2026&month=8").json()["has_data"] is False
    assert client.get("/analysis/monthly?year=2026&month=13").status_code == 422
    assert client.post("/money-coach/run", json={"year": 2026, "month": 8}).status_code in (404, 405)
