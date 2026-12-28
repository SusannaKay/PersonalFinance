
import sqlite3

import db


def test_budget_cut_suggestions_prioritize_discretionary_categories_for_next_month(tmp_path, monkeypatch):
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
            ("2026-08-03", "Restaurant", "Restaurant", -300.0, "ristoranti-delivery", "expense"),
            ("2026-08-04", "Shop", "Shop", -200.0, "shopping", "expense"),
            ("2026-08-05", "Market", "Market", -250.0, "groceries", "expense"),
            ("2026-08-06", "Spotify", "Spotify", -50.0, "subscriptions", "expense"),
        ],
    )
    conn.commit()
    conn.close()
    db.upsert_category_budget(2026, 9, "ristoranti-delivery", 300.0)
    db.upsert_category_budget(2026, 9, "shopping", 200.0)
    db.upsert_category_budget(2026, 9, "groceries", 250.0)
    db.upsert_category_budget(2026, 9, "subscriptions", 50.0)
    db.upsert_recurring_rule(
        merchant_clean="Spotify",
        status="confirmed",
        expected_amount=50.0,
        expected_day=6,
        category_id="subscriptions",
        interval_months=1,
    )

    plan = db.suggest_budget_cuts(
        source_year=2026,
        source_month=8,
        target_year=2026,
        target_month=9,
        target_total=700.0,
    )

    assert plan["current_budget_total"] == 800.0
    assert plan["target_total"] == 700.0
    assert plan["cut_needed"] == 100.0
    assert plan["projected_total_after_cuts"] == 700.0
    assert [item["category_id"] for item in plan["suggestions"]] == ["ristoranti-delivery", "shopping"]
    assert plan["suggestions"][0]["cut_amount"] == 60.0
    assert plan["suggestions"][0]["suggested_budget"] == 240.0
    assert plan["suggestions"][0]["difficulty"] == "facile"
    assert plan["suggestions"][1]["cut_amount"] == 40.0
    assert plan["suggestions"][1]["suggested_budget"] == 160.0
    assert all(item["category_id"] != "subscriptions" for item in plan["suggestions"])


def test_apply_budget_cut_suggestions_writes_next_month_budgets(tmp_path, monkeypatch):
    db_path = tmp_path / "bank.db"
    monkeypatch.setattr(db, "DB_PATH", db_path)
    db.init_db()
    db.create_category("Ristoranti & Delivery")
    conn = sqlite3.connect(db_path)
    conn.executemany(
        """
        INSERT INTO transactions (
            date, merchant_raw, merchant_clean, amount, category_id, transaction_type, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """,
        [
            ("2026-08-03", "Restaurant", "Restaurant", -300.0, "ristoranti-delivery", "expense"),
            ("2026-08-04", "Shop", "Shop", -200.0, "shopping", "expense"),
        ],
    )
    conn.commit()
    conn.close()
    db.upsert_category_budget(2026, 9, "ristoranti-delivery", 300.0)
    db.upsert_category_budget(2026, 9, "shopping", 200.0)

    plan = db.apply_budget_cut_suggestions(
        source_year=2026,
        source_month=8,
        target_year=2026,
        target_month=9,
        target_total=420.0,
    )
    budgets = {row["category_id"]: row for row in db.get_monthly_budgets_with_actuals(2026, 9)}

    assert plan["applied"] is True
    assert budgets["ristoranti-delivery"]["budget"] == 252.0
    assert budgets["shopping"]["budget"] == 168.0


def test_budget_cut_suggestions_use_source_month_spending_not_target_budgets(tmp_path, monkeypatch):
    db_path = tmp_path / "bank.db"
    monkeypatch.setattr(db, "DB_PATH", db_path)
    db.init_db()
    db.create_category("Ristoranti & Delivery")
    conn = sqlite3.connect(db_path)
    conn.executemany(
        """
        INSERT INTO transactions (
            date, merchant_raw, merchant_clean, amount, category_id, transaction_type, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """,
        [
            ("2026-07-03", "Restaurant", "Restaurant", -120.0, "ristoranti-delivery", "expense"),
            ("2026-08-03", "Restaurant", "Restaurant", -500.0, "ristoranti-delivery", "expense"),
        ],
    )
    conn.commit()
    conn.close()
    db.upsert_category_budget(2026, 9, "ristoranti-delivery", 500.0)

    plan = db.suggest_budget_cuts(
        source_year=2026,
        source_month=7,
        target_year=2026,
        target_month=9,
        target_total=100.0,
    )

    assert plan["current_budget_total"] == 120.0
    assert plan["suggestions"][0]["current_budget"] == 120.0
    assert plan["suggestions"][0]["actual_spent"] == 120.0
