import sqlite3

import db
from src.routers.behavior import _build_money_coach_snapshot


def test_monthly_budgets_are_persisted_and_joined_with_actuals(tmp_path, monkeypatch):
    db_path = tmp_path / "bank.db"
    monkeypatch.setattr(db, "DB_PATH", db_path)
    db.init_db()

    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        INSERT INTO transactions (
            date, merchant_raw, merchant_clean, amount, category_id, transaction_type, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """,
        ("2026-08-03", "Supermarket", "Supermarket", -75.50, "groceries", "expense"),
    )
    conn.commit()
    conn.close()

    db.upsert_category_budget(2026, 8, "groceries", 360.0)

    rows = db.get_monthly_budgets_with_actuals(2026, 8)

    groceries = next(row for row in rows if row["category_id"] == "groceries")
    assert groceries["label"] == "Spesa Alimentare"
    assert groceries["budget"] == 360.0
    assert groceries["actual"] == 75.50
    assert groceries["remaining"] == 284.50
    assert groceries["completion"] == 75.50 / 360.0
    assert groceries["status"] == "on_track"


def test_recurring_candidates_detect_monthly_subscriptions(tmp_path, monkeypatch):
    db_path = tmp_path / "bank.db"
    monkeypatch.setattr(db, "DB_PATH", db_path)
    db.init_db()
    conn = sqlite3.connect(db_path)
    conn.executemany(
        """
        INSERT INTO transactions (
            date, merchant_raw, merchant_clean, amount, category_id, transaction_type, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """,
        [
            ("2026-05-05", "Spotify", "Spotify", -10.99, "subscriptions", "expense"),
            ("2026-06-05", "Spotify", "Spotify", -10.99, "subscriptions", "expense"),
            ("2026-07-05", "Spotify", "Spotify", -10.99, "subscriptions", "expense"),
            ("2026-07-18", "One shot", "One shot", -80.0, "shopping", "expense"),
        ],
    )
    conn.commit()
    conn.close()

    rows = db.get_recurring_expense_candidates(2026, 8, lookback_months=4)

    assert rows == [
        {
            "merchant_clean": "Spotify",
            "category_id": "subscriptions",
            "label": db.CATEGORIES["subscriptions"],
            "average_amount": 10.99,
            "last_amount": 10.99,
            "occurrences": 3,
            "last_seen": "2026-07-05",
            "expected_day": 5,
            "interval_months": 1,
            "frequency_label": "mensile",
            "monthly_equivalent": 10.99,
            "paid_this_month": False,
            "rule_status": "auto",
            "is_confirmed": False,
        }
    ]


def test_savings_objectives_compute_progress_from_account_keyword(tmp_path, monkeypatch):
    db_path = tmp_path / "bank.db"
    monkeypatch.setattr(db, "DB_PATH", db_path)
    db.init_db()
    conn = sqlite3.connect(db_path)
    conn.executemany(
        """
        INSERT INTO transactions (
            date, merchant_raw, merchant_clean, amount, account, category_id, transaction_type, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """,
        [
            ("2026-08-02", "accantonamento", "Accantonamento", 150.0, "Fondo viaggio", "work", "income"),
            ("2026-08-10", "extra", "Extra", 50.0, "Fondo viaggio", "work", "income"),
            ("2026-08-15", "prelievo", "Prelievo", -20.0, "Fondo viaggio", "travel", "expense"),
        ],
    )
    conn.commit()
    conn.close()

    db.upsert_savings_objective(
        name="Weekend fuori porta",
        target_amount=1200.0,
        start_date="2026-08-01",
        end_date="2027-01-01",
        account_keyword="Fondo viaggio",
    )

    rows = db.get_savings_objectives()

    assert len(rows) == 1
    assert rows[0]["name"] == "Weekend fuori porta"
    assert rows[0]["target_amount"] == 1200.0
    assert rows[0]["progress_amount"] == 180.0
    assert rows[0]["remaining_amount"] == 1020.0
    assert rows[0]["completion"] == 0.15


def test_savings_objectives_compute_progress_from_manual_contributions(tmp_path, monkeypatch):
    db_path = tmp_path / "bank.db"
    monkeypatch.setattr(db, "DB_PATH", db_path)
    db.init_db()

    objective = db.upsert_savings_objective(
        name="Fondo emergenza",
        target_amount=1000.0,
        start_date="2026-08-01",
        end_date="2026-12-01",
        account_keyword=None,
    )
    db.add_objective_contribution(objective["id"], 100.0)
    db.add_objective_contribution(objective["id"], 50.0)

    rows = db.get_savings_objectives()

    assert len(rows) == 1
    assert rows[0]["progress_amount"] == 150.0
    assert rows[0]["remaining_amount"] == 850.0
    assert rows[0]["completion"] == 0.15


def test_objective_contribution_endpoint_returns_updated_objective(tmp_path, monkeypatch):
    db_path = tmp_path / "bank.db"
    monkeypatch.setattr(db, "DB_PATH", db_path)
    db.init_db()
    objective = db.upsert_savings_objective(name="Viaggio", target_amount=500.0)

    from fastapi.testclient import TestClient
    from src.api import app

    client = TestClient(app)
    response = client.post(
        f"/objectives/{objective['id']}/contributions",
        json={"amount": 125.0},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["progress_amount"] == 125.0
    assert payload["remaining_amount"] == 375.0
    assert payload["completion"] == 0.25



def test_recurring_rules_confirm_ignore_and_override_candidates(tmp_path, monkeypatch):
    db_path = tmp_path / "bank.db"
    monkeypatch.setattr(db, "DB_PATH", db_path)
    db.init_db()
    conn = sqlite3.connect(db_path)
    conn.executemany(
        """
        INSERT INTO transactions (
            date, merchant_raw, merchant_clean, amount, category_id, transaction_type, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """,
        [
            ("2026-05-05", "Spotify", "Spotify", -10.99, "subscriptions", "expense"),
            ("2026-06-05", "Spotify", "Spotify", -10.99, "subscriptions", "expense"),
            ("2026-07-05", "Spotify", "Spotify", -10.99, "subscriptions", "expense"),
            ("2026-05-20", "Steam", "Steam", -6.00, "entertainment", "expense"),
            ("2026-06-21", "Steam", "Steam", -8.00, "entertainment", "expense"),
            ("2026-07-22", "Steam", "Steam", -7.00, "entertainment", "expense"),
        ],
    )
    conn.commit()
    conn.close()

    db.upsert_recurring_rule(
        merchant_clean="Spotify",
        status="confirmed",
        expected_amount=12.99,
        expected_day=7,
        category_id="subscriptions",
    )
    db.upsert_recurring_rule(merchant_clean="Steam", status="ignored")

    rows = db.get_recurring_expense_candidates(2026, 8, lookback_months=4)

    assert rows == [
        {
            "merchant_clean": "Spotify",
            "category_id": "subscriptions",
            "label": db.CATEGORIES["subscriptions"],
            "average_amount": 12.99,
            "last_amount": 10.99,
            "occurrences": 3,
            "last_seen": "2026-07-05",
            "expected_day": 7,
            "interval_months": 1,
            "frequency_label": "mensile",
            "monthly_equivalent": 12.99,
            "paid_this_month": False,
            "rule_status": "confirmed",
            "is_confirmed": True,
        }
    ]


def test_fixed_vs_variable_monthly_breakdown_uses_confirmed_recurring_rules(tmp_path, monkeypatch):
    db_path = tmp_path / "bank.db"
    monkeypatch.setattr(db, "DB_PATH", db_path)
    db.init_db()
    conn = sqlite3.connect(db_path)
    conn.executemany(
        """
        INSERT INTO transactions (
            date, merchant_raw, merchant_clean, amount, category_id, transaction_type, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """,
        [
            ("2026-08-05", "Spotify", "Spotify", -12.99, "subscriptions", "expense"),
            ("2026-08-08", "Groceries", "Groceries", -50.00, "groceries", "expense"),
            ("2026-08-09", "Book", "Bookshop", -20.00, "shopping", "expense"),
        ],
    )
    conn.commit()
    conn.close()
    db.upsert_recurring_rule(
        merchant_clean="Spotify",
        status="confirmed",
        expected_amount=12.99,
        expected_day=5,
        category_id="subscriptions",
    )

    breakdown = db.get_fixed_variable_breakdown(2026, 8)

    assert breakdown == {
        "fixed_paid": 12.99,
        "fixed_expected": 12.99,
        "variable_spent": 70.0,
        "total_spent": 82.99,
        "unpaid_expected": 0.0,
    }



def test_recurring_candidates_detect_non_monthly_frequencies_and_monthly_equivalent(tmp_path, monkeypatch):
    db_path = tmp_path / "bank.db"
    monkeypatch.setattr(db, "DB_PATH", db_path)
    db.init_db()
    conn = sqlite3.connect(db_path)
    conn.executemany(
        """
        INSERT INTO transactions (
            date, merchant_raw, merchant_clean, amount, category_id, transaction_type, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """,
        [
            ("2026-02-10", "Electricity", "Electricity", -120.0, "utilities", "expense"),
            ("2026-04-10", "Electricity", "Electricity", -122.0, "utilities", "expense"),
            ("2026-06-10", "Electricity", "Electricity", -118.0, "utilities", "expense"),
            ("2025-12-15", "Car tax", "Car tax", -240.0, "car", "expense"),
            ("2026-04-15", "Car tax", "Car tax", -244.0, "car", "expense"),
            ("2026-08-15", "Car tax", "Car tax", -248.0, "car", "expense"),
            ("2025-08-01", "Domain", "Domain", -96.0, "work", "expense"),
            ("2026-08-01", "Domain", "Domain", -108.0, "work", "expense"),
        ],
    )
    conn.commit()
    conn.close()

    rows = db.get_recurring_expense_candidates(2026, 9, lookback_months=14)
    by_merchant = {row["merchant_clean"]: row for row in rows}

    assert by_merchant["Electricity"]["interval_months"] == 2
    assert by_merchant["Electricity"]["frequency_label"] == "bimestrale"
    assert by_merchant["Electricity"]["monthly_equivalent"] == 60.0
    assert by_merchant["Car tax"]["interval_months"] == 4
    assert by_merchant["Car tax"]["frequency_label"] == "quadrimestrale"
    assert by_merchant["Car tax"]["monthly_equivalent"] == 61.0
    assert by_merchant["Domain"]["interval_months"] == 12
    assert by_merchant["Domain"]["frequency_label"] == "annuale"
    assert by_merchant["Domain"]["monthly_equivalent"] == 8.5


def test_recurring_rule_can_override_interval_and_breakdown_uses_monthly_equivalent(tmp_path, monkeypatch):
    db_path = tmp_path / "bank.db"
    monkeypatch.setattr(db, "DB_PATH", db_path)
    db.init_db()
    db.upsert_recurring_rule(
        merchant_clean="Electricity",
        status="confirmed",
        expected_amount=120.0,
        expected_day=10,
        category_id="subscriptions",
        interval_months=2,
    )

    breakdown = db.get_fixed_variable_breakdown(2026, 9)

    assert breakdown["fixed_expected"] == 60.0
    assert breakdown["unpaid_expected"] == 60.0



def test_confirmed_recurring_rules_are_listed_before_auto_candidates(tmp_path, monkeypatch):
    db_path = tmp_path / "bank.db"
    monkeypatch.setattr(db, "DB_PATH", db_path)
    db.init_db()
    conn = sqlite3.connect(db_path)
    conn.executemany(
        """
        INSERT INTO transactions (
            date, merchant_raw, merchant_clean, amount, category_id, transaction_type, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """,
        [
            ("2026-05-05", "Spotify", "Spotify", -10.99, "subscriptions", "expense"),
            ("2026-06-05", "Spotify", "Spotify", -10.99, "subscriptions", "expense"),
            ("2026-07-05", "Spotify", "Spotify", -10.99, "subscriptions", "expense"),
            ("2026-05-10", "Big Auto", "Big Auto", -99.0, "subscriptions", "expense"),
            ("2026-06-10", "Big Auto", "Big Auto", -99.0, "subscriptions", "expense"),
            ("2026-07-10", "Big Auto", "Big Auto", -99.0, "subscriptions", "expense"),
        ],
    )
    conn.commit()
    conn.close()

    db.upsert_recurring_rule(
        merchant_clean="Spotify",
        status="confirmed",
        expected_amount=10.99,
        expected_day=5,
        category_id="subscriptions",
    )

    rows = db.get_recurring_expense_candidates(2026, 8, lookback_months=4)

    assert [row["merchant_clean"] for row in rows] == ["Spotify", "Big Auto"]
    assert rows[0]["is_confirmed"] is True
    assert rows[1]["is_confirmed"] is False



def test_money_coach_snapshot_includes_planning_context(tmp_path, monkeypatch):
    db_path = tmp_path / "bank.db"
    monkeypatch.setattr(db, "DB_PATH", db_path)
    db.init_db()
    conn = sqlite3.connect(db_path)
    conn.executemany(
        """
        INSERT INTO transactions (
            date, merchant_raw, merchant_clean, amount, category_id, transaction_type, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """,
        [
            ("2026-08-05", "Spotify", "Spotify", -12.99, "subscriptions", "expense"),
            ("2026-08-07", "Market", "Market", -70.00, "groceries", "expense"),
        ],
    )
    conn.commit()
    conn.close()
    db.upsert_category_budget(2026, 8, "groceries", 300.0)
    db.upsert_recurring_rule(
        merchant_clean="Spotify",
        status="confirmed",
        expected_amount=12.99,
        expected_day=5,
        category_id="subscriptions",
        interval_months=1,
    )
    db.upsert_savings_objective(name="Fondo serenità", target_amount=1000.0)

    conn = db.get_connection()
    try:
        snapshot = _build_money_coach_snapshot(conn, 2026, 8, "Dove posso alleggerire?")
    finally:
        conn.close()

    assert snapshot["planning_context"]["budgets"][0]["category_id"] == "groceries"
    assert snapshot["planning_context"]["fixed_variable_breakdown"]["fixed_expected"] == 12.99
    assert snapshot["planning_context"]["recurring_rules"][0]["merchant_clean"] == "Spotify"
    assert snapshot["planning_context"]["savings_objectives"][0]["name"] == "Fondo serenità"
    assert "Dove sto perdendo più soldi" in snapshot["suggested_questions"][0]
