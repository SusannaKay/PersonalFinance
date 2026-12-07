import sqlite3

import pandas as pd

import db
from src.category_assigner import assign_category_smart


def _init_assignment_db(path):
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE categories (id TEXT PRIMARY KEY, label TEXT NOT NULL);
        INSERT INTO categories (id, label) VALUES
            ('unknown', 'Non riconosciuto'),
            ('groceries', 'Spesa Alimentare'),
            ('transport', 'Trasporti'),
            ('travel', 'Viaggi'),
            ('health', 'Salute'),
            ('shopping', 'Shopping'),
            ('subscriptions', 'Abbonamenti'),
            ('ristoranti-delivery', 'Ristoranti & Delivery'),
            ('entertainment', 'Intrattenimento'),
            ('work', 'Lavoro'),
            ('investments', 'Investimenti');
        CREATE TABLE transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT,
            merchant_raw TEXT,
            merchant_clean TEXT,
            amount REAL,
            currency TEXT,
            account TEXT,
            category_id TEXT,
            source_file TEXT,
            source TEXT,
            transaction_type TEXT NOT NULL DEFAULT 'expense',
            created_at TEXT
        );
        CREATE TABLE merchant_category_overrides (
            merchant_clean TEXT PRIMARY KEY,
            category_id TEXT NOT NULL,
            source TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        """
    )
    conn.commit()
    conn.close()


def test_food_delivery_merchants_are_not_assigned_to_entertainment(tmp_path, monkeypatch):
    db_path = tmp_path / "bank.db"
    _init_assignment_db(db_path)
    monkeypatch.setattr(db, "DB_PATH", db_path)
    db.reload_categories_from_db()

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        for merchant in ["Just Eat Italy Srl", "Alice Pizza", "McDonald's", "Ristorante Pizzeria Rossi"]:
            category = assign_category_smart(conn, merchant, merchant, -12.5, merchant)
            assert category == "ristoranti-delivery"
    finally:
        conn.close()


def test_travel_and_subscription_merchants_use_specific_categories(tmp_path, monkeypatch):
    db_path = tmp_path / "bank.db"
    _init_assignment_db(db_path)
    monkeypatch.setattr(db, "DB_PATH", db_path)
    db.reload_categories_from_db()

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        assert assign_category_smart(conn, "Hostelworld.Com", "hostelworld.com", -10.0, "hostelworld.com") == "travel"
        assert assign_category_smart(conn, "Adr Mobility", "ADR Mobility", -10.0, "ADR Mobility") == "transport"
        assert assign_category_smart(conn, "Ovh", "OVH", -10.0, "OVH") == "subscriptions"
    finally:
        conn.close()


def test_internal_account_movements_are_skipped_on_save(tmp_path, monkeypatch):
    db_path = tmp_path / "bank.db"
    _init_assignment_db(db_path)
    monkeypatch.setattr(db, "DB_PATH", db_path)
    db.reload_categories_from_db()

    df = pd.DataFrame(
        [
            {
                "date": "2026-06-12",
                "merchant_raw": "Da EUR Conto deposito senza vincoli",
                "merchant_clean": "Da Eur Conto Deposito Senza Vincoli",
                "amount": 200,
                "currency": "EUR",
                "account": "main",
                "category": "groceries",
                "source_file": "statement.csv",
            },
            {
                "date": "2026-06-12",
                "merchant_raw": "Just Eat Italy Srl",
                "merchant_clean": "Just Eat Italy Srl",
                "amount": -19,
                "currency": "EUR",
                "account": "main",
                "category": "ristoranti-delivery",
                "source_file": "statement.csv",
            },
        ]
    )

    inserted, skipped = db.save_transactions_from_df(df)

    conn = sqlite3.connect(db_path)
    try:
        rows = conn.execute("SELECT merchant_clean FROM transactions ORDER BY id").fetchall()
    finally:
        conn.close()

    assert inserted == 1
    assert skipped == 1
    assert rows == [("Just Eat Italy Srl",)]
