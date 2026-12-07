import sqlite3

import db
from fastapi.testclient import TestClient
from src.api import app


def test_monthly_transactions_endpoint_lists_all_month_transactions_with_labels_and_tags(tmp_path, monkeypatch):
    db_path = tmp_path / "bank.db"
    monkeypatch.setattr(db, "DB_PATH", db_path)
    db.init_db()

    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.executemany(
        """
        INSERT INTO transactions (
            date, merchant_raw, merchant_clean, amount, category_id, transaction_type, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """,
        [
            ("2026-08-10", "Market raw", "Market", -32.50, "groceries", "expense"),
            ("2026-08-03", "Salary raw", "Salary", 1200.00, "work", "income"),
            ("2026-07-31", "Old raw", "Old", -9.99, "shopping", "expense"),
        ],
    )
    tx_id = cur.execute(
        "SELECT id FROM transactions WHERE merchant_clean = ?",
        ("Market",),
    ).fetchone()[0]
    cur.execute("INSERT INTO tags (name) VALUES (?)", ("casa",))
    tag_id = cur.lastrowid
    cur.execute(
        "INSERT INTO transaction_tags (transaction_id, tag_id) VALUES (?, ?)",
        (tx_id, tag_id),
    )
    conn.commit()
    conn.close()

    response = TestClient(app).get("/transactions", params={"year": 2026, "month": 8})

    assert response.status_code == 200
    payload = response.json()
    assert payload["year"] == 2026
    assert payload["month"] == 8
    assert payload["total"] == 2
    assert [tx["merchant_clean"] for tx in payload["transactions"]] == ["Salary", "Market"]
    market = payload["transactions"][1]
    assert market["category_id"] == "groceries"
    assert market["category_label"] == "Spesa Alimentare"
    assert market["transaction_type"] == "expense"
    assert market["tags"] == ["casa"]
