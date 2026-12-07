"""Transaction persistence, import deduplication, and bulk category updates."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Sequence, Tuple

import pandas as pd

from . import (
    CATEGORIES,
    _clean_text,
    _coerce_amount_value,
    _ensure_category_exists,
    _ensure_override_table,
    _normalize_category,
    _normalize_date,
    _read_excluded_import_merchants,
    classify_transaction_type,
    get_connection,
    is_internal_account_movement,
    logger,
)
from .merchants import set_merchant_category_rule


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
    inserted = 0
    skipped = 0
    now = datetime.utcnow().isoformat()

    excluded_count = 0

    try:
        cur = conn.cursor()
        _ensure_override_table(conn)
        excluded_merchants = _read_excluded_import_merchants(conn)
        cur.execute("SELECT merchant_clean, category_id FROM merchant_category_overrides")
        overrides = {row[0]: row[1] for row in cur.fetchall()}
        cur.execute(
            "SELECT date, amount, merchant_clean, account FROM transactions"
        )
        # Count, not just record, each existing (date, amount, merchant, account)
        # combination: two genuinely distinct transactions can legitimately share
        # the same signature (e.g. two identical coffees the same day). Only the
        # Nth occurrence beyond what is already stored is treated as a duplicate
        # re-import, so repeated-but-real rows within a single import are kept.
        existing_signature_counts: Dict[Tuple, int] = {}
        for row_db in cur.fetchall():
            try:
                normalized_date = _normalize_date(row_db[0]) if row_db[0] else None
            except ValueError:
                normalized_date = row_db[0]
            key = (normalized_date, row_db[1], row_db[2], row_db[3])
            existing_signature_counts[key] = existing_signature_counts.get(key, 0) + 1
        batch_signature_counts: Dict[Tuple, int] = {}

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
            source_value = _clean_text(row.get("source")) or "financeapp"
            if not date_value or not merchant_clean or not merchant_raw:
                print("Skipping row missing mandatory fields date/merchant.")
                skipped += 1
                continue
            if merchant_clean.strip().lower() in excluded_merchants:
                excluded_count += 1
                skipped += 1
                continue
            signature = (
                date_value,
                amount_value,
                merchant_clean,
                account_value,
            )
            occurrence_index = batch_signature_counts.get(signature, 0)
            batch_signature_counts[signature] = occurrence_index + 1
            if occurrence_index < existing_signature_counts.get(signature, 0):
                skipped += 1
                continue

            category_id = _normalize_category(row.get("category"))
            if is_internal_account_movement(
                merchant_clean=merchant_clean,
                merchant_raw=merchant_raw,
                category_id=category_id,
                source=source_value,
            ):
                skipped += 1
                continue
            override_category = overrides.get(merchant_clean)
            if override_category:
                category_id = override_category
            _ensure_category_exists(cur, category_id)
            cur.execute(
                """
                INSERT INTO transactions (
                    date, merchant_raw, merchant_clean, amount, currency,
                    account, category_id, transaction_type, source_file, source, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    date_value,
                    merchant_raw,
                    merchant_clean,
                    amount_value,
                    _clean_text(row.get("currency")),
                    account_value,
                    category_id,
                    classify_transaction_type(
                        amount_value,
                        merchant_clean=merchant_clean,
                        merchant_raw=merchant_raw,
                        category_id=category_id,
                        source=source_value,
                    ),
                    _clean_text(row.get("source_file")),
                    source_value,
                    now,
                ),
            )
            inserted += 1
        conn.commit()
    finally:
        conn.close()

    if excluded_count:
        logger.info(
            "Skipped %d row(s) during import matching excluded merchants %s",
            excluded_count,
            sorted(excluded_merchants),
        )

    return inserted, skipped


def update_transactions_category(
    transaction_ids: Sequence[int],
    category_id: str,
    persist_rule: bool = False,
) -> Dict[str, int]:
    """Update the category of the given transaction ids.

    Returns a dict with two independent counts:
      - "updated_by_ids": rows updated among the requested transaction_ids
        (this is the number the caller actually asked to change).
      - "updated_by_rule": additional rows updated because persist_rule=True
        also applied the new category to every other transaction sharing the
        same merchant_clean. 0 when persist_rule is False or no extra rows
        were affected.
    These are reported separately instead of being collapsed into one number,
    since a caller updating a handful of ids should not see a much larger
    count silently substituted for what they requested.
    """

    if not transaction_ids:
        raise ValueError("transaction_ids is required")
    normalized_ids: list[int] = []
    for value in transaction_ids:
        try:
            tx_id = int(value)
        except (TypeError, ValueError):
            continue
        if tx_id > 0:
            normalized_ids.append(tx_id)
    if not normalized_ids:
        raise ValueError("transaction_ids is required")

    normalized_category = (
        category_id if category_id in CATEGORIES else _normalize_category(category_id)
    )
    if normalized_category not in CATEGORIES:
        raise ValueError(f"Unknown category_id: {category_id}")

    conn = get_connection()
    try:
        cur = conn.cursor()
        _ensure_category_exists(cur, normalized_category)
        placeholders = ",".join("?" for _ in normalized_ids)
        params: list[Any] = [normalized_category, *normalized_ids]
        cur.execute(
            f"UPDATE transactions SET category_id = ? WHERE id IN ({placeholders})",
            params,
        )
        updated_by_ids = cur.rowcount
        updated_by_rule = 0

        if persist_rule and updated_by_ids:
            cur.execute(
                f"SELECT DISTINCT merchant_clean FROM transactions WHERE id IN ({placeholders})",
                normalized_ids,
            )
            merchant_values = [row[0] for row in cur.fetchall() if row[0]]
            for merchant_value in merchant_values:
                set_merchant_category_rule(
                    merchant_value,
                    normalized_category,
                    source="user",
                    conn=conn,
                )
            if merchant_values:
                merchant_placeholders = ",".join("?" for _ in merchant_values)
                cur.execute(
                    f"""
                    UPDATE transactions SET category_id = ?
                    WHERE merchant_clean IN ({merchant_placeholders}) AND id NOT IN ({placeholders})
                    """,
                    [normalized_category, *merchant_values, *normalized_ids],
                )
                updated_by_rule = cur.rowcount
        conn.commit()
        return {"updated_by_ids": updated_by_ids, "updated_by_rule": updated_by_rule}
    finally:
        conn.close()


def delete_transaction(transaction_id: int) -> bool:
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM transactions WHERE id = ?", (transaction_id,))
        deleted = cur.rowcount > 0
        conn.commit()
        return deleted
    finally:
        conn.close()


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
