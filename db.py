"""Simple SQLite helpers for storing cleaned bank transactions."""
from __future__ import annotations

import argparse
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, Optional, Tuple

import pandas as pd

from src.amount_utils import normalize_amount_value

DB_PATH = Path("bank_cleaner.db")

CATEGORIES = {
    "housing": "Casa & Bollette",
    "groceries": "Spesa Alimentare",
    "health": "Salute & Benessere",
    "transport": "Trasporti",
    "car": "Auto & Mobilità",
    "tabacchi": "Tabacchi",
    "shopping": "Shopping & Extra",
    "pets": "Animali",
    "subscriptions": "Ricorrenze & Abbonamenti",
    "entertainment": "Intrattenimento & Tempo libero",
    "travel": "Viaggi",
    "work": "Lavoro / Formazione",
    "investments": "Investimenti & Risparmio",
    "unknown": "Non riconosciuto",
}

CATEGORY_LABEL_TO_ID = {label: cat_id for cat_id, label in CATEGORIES.items()}
CATEGORY_LABEL_TO_ID.setdefault("Non riconosciuto", "unknown")

CATEGORY_ALIAS_TO_ID = {
    "food & groceries": "groceries",
    "food": "groceries",
    "groceries": "groceries",
    "transport": "transport",
    "transportation": "transport",
    "housing & utilities": "housing",
    "housing": "housing",
    "utilities": "housing",
    "tobacco & tabacchi": "tabacchi",
    "tabacchi": "tabacchi",
    "tobacco": "tabacchi",
    "shopping": "shopping",
    "subscriptions": "subscriptions",
    "entertainment": "entertainment",
    "other": "unknown",
}

RULE_SOURCES = {"user", "auto", "ai"}


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.executescript(
            """
            PRAGMA foreign_keys = ON;

            CREATE TABLE IF NOT EXISTS categories (
                id TEXT PRIMARY KEY,
                label TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS tags (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL,
                archived INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                merchant_raw TEXT NOT NULL,
                merchant_clean TEXT NOT NULL,
                amount REAL NOT NULL,
                currency TEXT,
                account TEXT,
                category_id TEXT NOT NULL,
                source_file TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY(category_id) REFERENCES categories(id)
            );

            CREATE TABLE IF NOT EXISTS transaction_tags (
                transaction_id INTEGER NOT NULL,
                tag_id INTEGER NOT NULL,
                PRIMARY KEY (transaction_id, tag_id),
                FOREIGN KEY(transaction_id) REFERENCES transactions(id) ON DELETE CASCADE,
                FOREIGN KEY(tag_id) REFERENCES tags(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS merchant_category_overrides (
                merchant_clean TEXT PRIMARY KEY,
                category_id TEXT NOT NULL,
                source TEXT NOT NULL DEFAULT 'user',
                updated_at TEXT NOT NULL,
                FOREIGN KEY(category_id) REFERENCES categories(id)
            );
            """
        )

        existing = {
            row[0] for row in cur.execute("SELECT id FROM categories").fetchall()
        }
        for cat_id, label in CATEGORIES.items():
            if cat_id not in existing:
                cur.execute(
                    "INSERT INTO categories (id, label) VALUES (?, ?)", (cat_id, label)
                )
        conn.commit()
    finally:
        conn.close()


def _ensure_override_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS merchant_category_overrides (
            merchant_clean TEXT PRIMARY KEY,
            category_id TEXT NOT NULL,
            source TEXT NOT NULL DEFAULT 'user',
            updated_at TEXT NOT NULL,
            FOREIGN KEY(category_id) REFERENCES categories(id)
        )
        """
    )
    info = conn.execute("PRAGMA table_info(merchant_category_overrides)").fetchall()
    columns = {row[1] for row in info}
    if "source" not in columns:
        conn.execute(
            "ALTER TABLE merchant_category_overrides ADD COLUMN source TEXT NOT NULL DEFAULT 'user'"
        )


def _ensure_category_exists(cur: sqlite3.Cursor, category_id: str) -> None:
    label = CATEGORIES.get(category_id)
    if not label:
        raise ValueError(f"Unknown category_id: {category_id}")
    cur.execute(
        "INSERT OR IGNORE INTO categories (id, label) VALUES (?, ?)",
        (category_id, label),
    )


def _normalize_category(label: str | None) -> str:
    if not label:
        return "unknown"
    normalized = str(label).strip()
    if not normalized:
        return "unknown"
    if normalized in CATEGORIES:
        return normalized
    return CATEGORY_LABEL_TO_ID.get(normalized, CATEGORY_ALIAS_TO_ID.get(normalized.lower(), "unknown"))


def _normalize_date(value: object) -> str:
    if value is None:
        raise ValueError("date is required")
    text = str(value).strip()
    if not text:
        raise ValueError("date is empty")
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    raise ValueError(f"Unsupported date format: {text}")


def _coerce_amount_value(value) -> float:
    if value is None:
        raise ValueError("amount is required")
    normalized = normalize_amount_value(value)
    if normalized is None:
        raise ValueError("amount is empty or invalid")
    return normalized


def _clean_text(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, float) and pd.isna(value):
        return None
    text = str(value).strip()
    return text or None


def get_transaction_by_id(conn, tx_id: int) -> Dict[str, Any] | None:
    """
    Load a single transaction row by id and return it as a dict with at least:
      - id
      - date
      - merchant_clean
      - merchant_raw
      - amount
      - category_id
    Return None if not found.
    """

    cur = conn.cursor()
    cur.execute(
        """
        SELECT id, date, merchant_clean, merchant_raw, amount, category_id
        FROM transactions
        WHERE id = ?
        """,
        (tx_id,),
    )
    row = cur.fetchone()
    if not row:
        return None
    return {
        "id": int(row["id"]),
        "date": row["date"],
        "merchant_clean": row["merchant_clean"],
        "merchant_raw": row["merchant_raw"],
        "amount": row["amount"],
        "category_id": row["category_id"],
    }


def get_merchant_category_rule(
    merchant_clean: str, conn: Optional[sqlite3.Connection] = None
) -> Optional[str]:
    normalized = _clean_text(merchant_clean)
    if not normalized:
        return None

    owns_connection = conn is None
    active_conn = conn or get_connection()
    try:
        cur = active_conn.cursor()
        _ensure_override_table(active_conn)
        cur.execute(
            "SELECT category_id FROM merchant_category_overrides WHERE merchant_clean = ?",
            (normalized,),
        )
        row = cur.fetchone()
        return row[0] if row else None
    finally:
        if owns_connection:
            active_conn.close()


def infer_category_from_history(
    merchant_clean: str,
    min_ratio: float = 0.8,
    min_count: int = 3,
    conn: Optional[sqlite3.Connection] = None,
) -> Optional[str]:
    if min_ratio <= 0 or min_ratio > 1:
        raise ValueError("min_ratio must be within (0, 1]")
    if min_count <= 0:
        raise ValueError("min_count must be positive")
    normalized = _clean_text(merchant_clean)
    if not normalized:
        return None

    owns_connection = conn is None
    active_conn = conn or get_connection()
    try:
        cur = active_conn.cursor()
        cur.execute(
            """
            SELECT category_id, COUNT(*) as usage_count
            FROM transactions
            WHERE merchant_clean = ?
            GROUP BY category_id
            ORDER BY usage_count DESC
            """,
            (normalized,),
        )
        rows = cur.fetchall()
        if not rows:
            return None
        total = sum(row[1] for row in rows)
        if total < min_count:
            return None
        category_id, count = rows[0]
        if not category_id:
            return None
        ratio = count / total if total else 0
        if ratio >= min_ratio:
            return category_id
        return None
    finally:
        if owns_connection:
            active_conn.close()


def set_merchant_category_rule(
    merchant_clean: str,
    category_id: str,
    source: str = "user",
    conn: Optional[sqlite3.Connection] = None,
) -> None:
    normalized_merchant = _clean_text(merchant_clean)
    if not normalized_merchant:
        raise ValueError("merchant_clean is required")
    normalized_category = (
        category_id if category_id in CATEGORIES else _normalize_category(category_id)
    )
    if normalized_category not in CATEGORIES:
        raise ValueError(f"Unknown category_id: {category_id}")
    normalized_source = (source or "").strip().lower() or "user"
    if normalized_source not in RULE_SOURCES:
        raise ValueError(f"Invalid rule source: {source}")

    owns_connection = conn is None
    active_conn = conn or get_connection()
    active_conn.execute("PRAGMA foreign_keys = ON")
    try:
        cur = active_conn.cursor()
        _ensure_override_table(active_conn)
        _ensure_category_exists(cur, normalized_category)
        timestamp = datetime.utcnow().isoformat()
        cur.execute(
            """
            INSERT INTO merchant_category_overrides (merchant_clean, category_id, source, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(merchant_clean) DO UPDATE SET
                category_id = excluded.category_id,
                source = excluded.source,
                updated_at = excluded.updated_at
            """,
            (normalized_merchant, normalized_category, normalized_source, timestamp),
        )
        active_conn.commit()
    finally:
        if owns_connection:
            active_conn.close()


def save_transactions_from_df(df: pd.DataFrame) -> Tuple[int, int]:
    if df.empty:
        return 0, 0

    expected_cols = {
        "date",
        "merchant_raw",
        "merchant_clean",
        "amount",
        "currency",
        "account",
        "category",
        "source_file",
    }
    missing = expected_cols - set(df.columns)
    if missing:
        raise ValueError(f"Missing columns in DataFrame: {missing}")

    conn = get_connection()
    conn.execute("PRAGMA foreign_keys = ON")
    inserted = 0
    skipped = 0
    now = datetime.utcnow().isoformat()

    try:
        cur = conn.cursor()
        _ensure_override_table(conn)
        cur.execute("SELECT merchant_clean, category_id FROM merchant_category_overrides")
        overrides = {row[0]: row[1] for row in cur.fetchall()}
        cur.execute(
            "SELECT date, amount, merchant_clean, account FROM transactions"
        )
        existing_signatures = set()
        for row_db in cur.fetchall():
            try:
                normalized_date = _normalize_date(row_db[0]) if row_db[0] else None
            except ValueError:
                normalized_date = row_db[0]
            existing_signatures.add(
                (normalized_date, row_db[1], row_db[2], row_db[3])
            )

        for _, row in df.iterrows():
            try:
                amount_value = _coerce_amount_value(row["amount"])
            except ValueError:
                print(f"Skipping row with invalid amount: {row['amount']}")
                skipped += 1
                continue
            try:
                date_value = _normalize_date(row["date"])
            except ValueError as exc:
                print(f"Skipping row with invalid date: {row['date']} ({exc})")
                skipped += 1
                continue
            merchant_clean = _clean_text(row["merchant_clean"])
            merchant_raw = _clean_text(row["merchant_raw"])
            account_value = _clean_text(row.get("account"))
            if not date_value or not merchant_clean or not merchant_raw:
                print("Skipping row missing mandatory fields date/merchant.")
                skipped += 1
                continue
            if merchant_clean.strip().lower() == "paypal":
                print(f"Skipping PayPal placeholder transaction dated {date_value}")
                skipped += 1
                continue
            signature = (
                date_value,
                amount_value,
                merchant_clean,
                account_value,
            )
            if signature in existing_signatures:
                skipped += 1
                continue

            category_id = _normalize_category(row.get("category"))
            override_category = overrides.get(merchant_clean)
            if override_category:
                category_id = override_category
            _ensure_category_exists(cur, category_id)
            cur.execute(
                """
                INSERT INTO transactions (
                    date, merchant_raw, merchant_clean, amount, currency,
                    account, category_id, source_file, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    date_value,
                    merchant_raw,
                    merchant_clean,
                    amount_value,
                    _clean_text(row.get("currency")),
                    account_value,
                    category_id,
                    _clean_text(row.get("source_file")),
                    now,
                ),
            )
            existing_signatures.add(signature)
            inserted += 1
        conn.commit()
    finally:
        conn.close()

    return inserted, skipped


def ensure_tag(name: str) -> int:
    if not name:
        raise ValueError("Tag name is required")

    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT id FROM tags WHERE name = ?", (name,))
        row = cur.fetchone()
        if row:
            return row[0]

        cur.execute("INSERT INTO tags (name, archived) VALUES (?, 0)", (name,))
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def add_tag_to_transaction(transaction_id: int, tag_name: str) -> None:
    tag_id = ensure_tag(tag_name)
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT OR IGNORE INTO transaction_tags (transaction_id, tag_id)
            VALUES (?, ?)
            """,
            (transaction_id, tag_id),
        )
        conn.commit()
    finally:
        conn.close()


def remove_tag_from_transaction(transaction_id: int, tag_name: str) -> None:
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT id FROM tags WHERE name = ?", (tag_name,))
        row = cur.fetchone()
        if not row:
            return
        tag_id = row[0]
        cur.execute(
            "DELETE FROM transaction_tags WHERE transaction_id = ? AND tag_id = ?",
            (transaction_id, tag_id),
        )
        conn.commit()
    finally:
        conn.close()


def get_category_label(category_id: str) -> str:
    return CATEGORIES.get(category_id, category_id)


def get_category_monthly_trend(
    conn,
    category_id: str,
    year: int,
) -> Dict[str, Any]:
    """
    Compute monthly expenses for the provided category and year.
    """

    if not category_id:
        raise ValueError("category_id is required")

    start_key = f"{year:04d}-01-01"
    end_key = f"{year + 1:04d}-01-01"
    monthly_totals = {month: 0.0 for month in range(1, 13)}

    cur = conn.cursor()
    cur.execute(
        """
        SELECT strftime('%m', date) AS month_key, SUM(amount) AS total
        FROM transactions
        WHERE category_id = ? AND date >= ? AND date < ? AND amount < 0
        GROUP BY month_key
        """,
        (category_id, start_key, end_key),
    )
    for row in cur.fetchall():
        month_key = row[0]
        if not month_key:
            continue
        try:
            month_number = int(month_key)
        except (TypeError, ValueError):
            continue
        if 1 <= month_number <= 12:
            monthly_totals[month_number] = float(row[1] or 0.0)

    return {
        "category_id": category_id,
        "year": year,
        "points": [
            {"month": month, "amount": monthly_totals[month]}
            for month in range(1, 13)
        ],
    }


def set_merchant_category_override(merchant_clean: str, category_id: str) -> int:
    if not merchant_clean:
        raise ValueError("merchant_clean is required")
    normalized_merchant = _clean_text(merchant_clean)
    if not normalized_merchant:
        raise ValueError("merchant_clean is empty")
    normalized_category = (
        category_id if category_id in CATEGORIES else _normalize_category(category_id)
    )
    if normalized_category not in CATEGORIES:
        raise ValueError(f"Unknown category_id: {category_id}")

    conn = get_connection()
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        set_merchant_category_rule(
            normalized_merchant, normalized_category, source="user", conn=conn
        )
        cur = conn.cursor()
        cur.execute(
            "UPDATE transactions SET category_id = ? WHERE merchant_clean = ?",
            (normalized_category, normalized_merchant),
        )
        affected = cur.rowcount
        conn.commit()
        return affected
    finally:
        conn.close()


def delete_transaction(transaction_id: int) -> bool:
    conn = get_connection()
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM transactions WHERE id = ?", (transaction_id,))
        deleted = cur.rowcount > 0
        conn.commit()
        return deleted
    finally:
        conn.close()


def archive_tag(tag_name: str) -> None:
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            "UPDATE tags SET archived = 1 WHERE name = ?",
            (tag_name,),
        )
        conn.commit()
    finally:
        conn.close()


def _load_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(path)
    return pd.read_csv(path)


def main() -> None:
    parser = argparse.ArgumentParser(description="bank-cleaner DB helper")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="Initialise the SQLite database and seed categories")

    import_parser = sub.add_parser(
        "import_csv", help="Import cleaned transactions from a CSV"
    )
    import_parser.add_argument("csv_path", type=Path)

    args = parser.parse_args()

    if args.command == "init":
        init_db()
        print("Database initialised at", DB_PATH)
    elif args.command == "import_csv":
        df = _load_csv(args.csv_path)
        inserted, skipped = save_transactions_from_df(df)
        print(
            f"Import completed. Inserted {inserted} transactions, skipped {skipped} duplicates."
        )


if __name__ == "__main__":
    main()
