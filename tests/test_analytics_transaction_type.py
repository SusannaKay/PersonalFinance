import sqlite3

from analytics import compute_monthly_summary


def test_monthly_summary_excludes_transfers_and_refunds_from_income():
    conn = sqlite3.connect(":memory:")
    conn.execute(
        """
        CREATE TABLE transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            merchant_clean TEXT NOT NULL,
            amount REAL NOT NULL,
            category_id TEXT NOT NULL,
            transaction_type TEXT NOT NULL
        )
        """
    )
    conn.execute("CREATE TABLE categories (id TEXT PRIMARY KEY, label TEXT NOT NULL)")
    conn.execute("CREATE TABLE tags (id INTEGER PRIMARY KEY, name TEXT NOT NULL)")
    conn.execute("CREATE TABLE transaction_tags (transaction_id INTEGER, tag_id INTEGER)")
    conn.executemany(
        "INSERT INTO transactions (date, merchant_clean, amount, category_id, transaction_type) VALUES (?, ?, ?, ?, ?)",
        [
            ("2026-08-01", "Salary", 1000, "work", "income"),
            ("2026-08-02", "Revolut", 500, "work", "transfer"),
            ("2026-08-03", "Refund", 40, "shopping", "refund"),
            ("2026-08-04", "Groceries", -70, "groceries", "expense"),
        ],
    )

    summary = compute_monthly_summary(conn, 2026, 8)

    assert summary["total_income"] == 1000
    assert summary["total_expenses"] == -70
    assert summary["net"] == 930

    daily_net = {item["date"]: item["amount"] for item in summary["daily_net"]}
    assert daily_net["2026-08-01"] == 1000
    assert daily_net["2026-08-02"] == 0
    assert daily_net["2026-08-03"] == 0
    assert daily_net["2026-08-04"] == -70
