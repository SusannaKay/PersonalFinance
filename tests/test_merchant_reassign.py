import sqlite3

import db


def _init_minimal_db(path):
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE categories (id TEXT PRIMARY KEY, label TEXT NOT NULL);
        INSERT INTO categories (id, label) VALUES
            ('unknown', 'Non riconosciuto'),
            ('groceries', 'Spesa'),
            ('transport', 'Trasporti'),
            ('health', 'Salute');
        CREATE TABLE transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT,
            merchant_raw TEXT,
            merchant_clean TEXT,
            amount REAL,
            currency TEXT,
            account TEXT,
            category_id TEXT,
            category TEXT,
            source_file TEXT,
            source TEXT,
            transaction_type TEXT NOT NULL DEFAULT 'expense'
        );
        CREATE TABLE merchant_category_overrides (
            merchant_clean TEXT PRIMARY KEY,
            category_id TEXT NOT NULL,
            source TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        """
    )
    conn.executemany(
        "INSERT INTO transactions (date, merchant_clean, amount, category_id) VALUES (?, ?, ?, ?)",
        [
            ("2025-01-10", "Same Merchant", -10, "unknown"),
            ("2025-02-10", "Same Merchant", -20, "groceries"),
            ("2026-03-10", "Same Merchant", -30, "unknown"),
            ("2026-03-11", "Other Merchant", -40, "unknown"),
        ],
    )
    conn.commit()
    conn.close()


def test_set_merchant_category_override_updates_same_merchant_across_all_months(tmp_path, monkeypatch):
    db_path = tmp_path / "bank.db"
    _init_minimal_db(db_path)
    monkeypatch.setattr(db, "DB_PATH", db_path)

    affected = db.set_merchant_category_override("Same Merchant", "transport")

    conn = sqlite3.connect(db_path)
    same_rows = conn.execute(
        "SELECT date, category_id FROM transactions WHERE merchant_clean = ? ORDER BY date",
        ("Same Merchant",),
    ).fetchall()
    other_row = conn.execute(
        "SELECT category_id FROM transactions WHERE merchant_clean = ?",
        ("Other Merchant",),
    ).fetchone()
    override = conn.execute(
        "SELECT category_id FROM merchant_category_overrides WHERE merchant_clean = ?",
        ("Same Merchant",),
    ).fetchone()
    conn.close()

    assert affected == 3
    assert same_rows == [
        ("2025-01-10", "transport"),
        ("2025-02-10", "transport"),
        ("2026-03-10", "transport"),
    ]
    assert other_row == ("unknown",)
    assert override == ("transport",)


def test_bulk_category_update_with_persist_rule_updates_all_matching_merchants(tmp_path, monkeypatch):
    db_path = tmp_path / "bank.db"
    _init_minimal_db(db_path)
    monkeypatch.setattr(db, "DB_PATH", db_path)

    selected_id = 1
    result = db.update_transactions_category([selected_id], "health", persist_rule=True)

    conn = sqlite3.connect(db_path)
    same_categories = conn.execute(
        "SELECT category_id, COUNT(*) FROM transactions WHERE merchant_clean = ? GROUP BY category_id",
        ("Same Merchant",),
    ).fetchall()
    conn.close()

    # Only the explicitly requested id counts as "updated_by_ids"; the other
    # two rows sharing the same merchant are updated separately because the
    # rule was persisted, and reported under "updated_by_rule" instead of
    # being silently folded into the same count.
    assert result == {"updated_by_ids": 1, "updated_by_rule": 2}
    assert same_categories == [("health", 3)]
