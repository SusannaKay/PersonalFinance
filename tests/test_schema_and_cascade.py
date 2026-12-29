import sqlite3

import db


def test_init_db_creates_recurring_rules_and_planning_tables_directly(temp_db):
    conn = sqlite3.connect(temp_db)
    tables = {
        row[0]
        for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
    }
    conn.close()

    assert "recurring_rules" in tables
    assert "category_budgets" in tables
    assert "savings_objectives" in tables
    assert "objective_contributions" in tables


def test_get_connection_enables_foreign_keys_by_default(temp_db):
    conn = db.get_connection()
    try:
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    finally:
        conn.close()


def test_delete_category_blocked_by_existing_budget(temp_db):
    custom_category = db.create_category("Corsi di Formazione")
    db.upsert_category_budget(2026, 1, custom_category["id"], 200.0)

    try:
        db.delete_category(custom_category["id"])
    except ValueError as exc:
        assert "budget" in str(exc).lower()
    else:
        raise AssertionError("Expected ValueError when category has an active budget")


def test_delete_category_blocked_by_existing_recurring_rule(temp_db):
    custom_category = db.create_category("Abbonamento Palestra Custom")
    db.upsert_recurring_rule("Netflix", category_id=custom_category["id"])

    try:
        db.delete_category(custom_category["id"])
    except ValueError as exc:
        assert "ricorrente" in str(exc).lower()
    else:
        raise AssertionError("Expected ValueError when category has a recurring rule")


def test_delete_transaction_cascades_to_transaction_tags(temp_db):
    conn = db.get_connection()
    conn.execute(
        """
        INSERT INTO transactions (
            date, merchant_raw, merchant_clean, amount, category_id,
            transaction_type, source, created_at
        ) VALUES ('2026-01-01', 'Bar Roma', 'Bar Roma', -1.2, 'unknown', 'expense', 'financeapp', '2026-01-01T00:00:00')
        """
    )
    transaction_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    conn.commit()
    conn.close()

    conn = db.get_connection()
    tag_id = conn.execute("INSERT INTO tags (name) VALUES ('da-verificare')").lastrowid
    conn.execute("INSERT INTO transaction_tags (transaction_id, tag_id) VALUES (?, ?)", (transaction_id, tag_id))
    conn.commit()
    conn.close()

    conn = db.get_connection()
    tag_count_before = conn.execute(
        "SELECT COUNT(*) FROM transaction_tags WHERE transaction_id = ?", (transaction_id,)
    ).fetchone()[0]
    conn.close()
    assert tag_count_before == 1

    assert db.delete_transaction(transaction_id) is True

    conn = db.get_connection()
    tag_count_after = conn.execute(
        "SELECT COUNT(*) FROM transaction_tags WHERE transaction_id = ?", (transaction_id,)
    ).fetchone()[0]
    conn.close()
    assert tag_count_after == 0


def test_delete_savings_objective_cascades_to_contributions(temp_db):
    objective = db.upsert_savings_objective("Vacanza", 1000.0)
    objective_id = objective["id"]

    db.add_objective_contribution(objective_id, 100.0)

    conn = db.get_connection()
    contributions_before = conn.execute(
        "SELECT COUNT(*) FROM objective_contributions WHERE objective_id = ?", (objective_id,)
    ).fetchone()[0]
    conn.close()
    assert contributions_before == 1

    assert db.delete_savings_objective(objective_id) is True

    conn = db.get_connection()
    contributions_after = conn.execute(
        "SELECT COUNT(*) FROM objective_contributions WHERE objective_id = ?", (objective_id,)
    ).fetchone()[0]
    conn.close()
    assert contributions_after == 0
