"""Recurring expense rules and fixed/variable spending breakdown."""
from __future__ import annotations

from typing import Any, Dict, Optional

from . import (
    CATEGORIES,
    _clean_text,
    _ensure_category_exists,
    _ensure_moneycoach_feature_tables,
    _normalize_category,
    get_category_label,
    get_connection,
)


def _month_index(month_key: str) -> int:
    year_s, month_s = month_key.split("-", 1)
    return int(year_s) * 12 + int(month_s)


def _infer_interval_months(month_keys: list[str]) -> int:
    unique = sorted(set(month_keys))
    if len(unique) < 2:
        return 1
    gaps = [max(_month_index(unique[i]) - _month_index(unique[i - 1]), 1) for i in range(1, len(unique))]
    rounded = int(round(sum(gaps) / len(gaps)))
    if rounded <= 1:
        return 1
    if rounded <= 2:
        return 2
    if rounded <= 4:
        return 4
    if rounded <= 6:
        return 6
    return 12


def _frequency_label(interval_months: int) -> str:
    return {1: "mensile", 2: "bimestrale", 4: "quadrimestrale", 6: "semestrale", 12: "annuale"}.get(interval_months, f"ogni {interval_months} mesi")


def upsert_recurring_rule(
    merchant_clean: str,
    status: str = "confirmed",
    expected_amount: Optional[float] = None,
    expected_day: Optional[int] = None,
    category_id: Optional[str] = None,
    note: Optional[str] = None,
    interval_months: int = 1,
) -> Dict[str, Any]:
    normalized_merchant = _clean_text(merchant_clean)
    if not normalized_merchant:
        raise ValueError("merchant_clean is required")
    normalized_status = (status or "confirmed").strip().lower()
    if normalized_status not in {"confirmed", "ignored"}:
        raise ValueError("status must be confirmed or ignored")
    normalized_category = None
    if category_id:
        normalized_category = category_id if category_id in CATEGORIES else _normalize_category(category_id)
        if normalized_category not in CATEGORIES:
            raise ValueError(f"Unknown category_id: {category_id}")
    day_value = int(expected_day) if expected_day is not None else None
    if day_value is not None and not 1 <= day_value <= 31:
        raise ValueError("expected_day must be between 1 and 31")
    amount_value = float(expected_amount) if expected_amount is not None else None
    if amount_value is not None and amount_value < 0:
        raise ValueError("expected_amount cannot be negative")
    interval_value = max(int(interval_months or 1), 1)
    conn = get_connection()
    try:
        _ensure_moneycoach_feature_tables(conn)
        if normalized_category:
            _ensure_category_exists(conn.cursor(), normalized_category)
        conn.execute(
            """
            INSERT INTO recurring_rules (
                merchant_clean, status, expected_amount, expected_day, category_id, interval_months, note, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            ON CONFLICT(merchant_clean) DO UPDATE SET
                status = excluded.status,
                expected_amount = excluded.expected_amount,
                expected_day = excluded.expected_day,
                category_id = excluded.category_id,
                interval_months = excluded.interval_months,
                note = excluded.note,
                updated_at = CURRENT_TIMESTAMP
            """,
            (normalized_merchant, normalized_status, amount_value, day_value, normalized_category, interval_value, note),
        )
        conn.commit()
        return {
            "merchant_clean": normalized_merchant,
            "status": normalized_status,
            "expected_amount": amount_value,
            "expected_day": day_value,
            "category_id": normalized_category,
            "note": note,
            "interval_months": interval_value,
        }
    finally:
        conn.close()


def delete_recurring_rule(merchant_clean: str) -> bool:
    normalized_merchant = _clean_text(merchant_clean)
    conn = get_connection()
    try:
        _ensure_moneycoach_feature_tables(conn)
        cur = conn.cursor()
        cur.execute("DELETE FROM recurring_rules WHERE merchant_clean = ?", (normalized_merchant,))
        deleted = cur.rowcount > 0
        conn.commit()
        return deleted
    finally:
        conn.close()


def get_fixed_variable_breakdown(year: int, month: int) -> Dict[str, float]:
    if month < 1 or month > 12:
        raise ValueError("month must be between 1 and 12")
    start_key = f"{year:04d}-{month:02d}-01"
    end_key = f"{year + 1:04d}-01-01" if month == 12 else f"{year:04d}-{month + 1:02d}-01"
    conn = get_connection()
    try:
        _ensure_moneycoach_feature_tables(conn)
        fixed_paid_row = conn.execute(
            """
            SELECT COALESCE(SUM(ABS(t.amount)), 0) AS total
            FROM transactions AS t
            JOIN recurring_rules AS r ON r.merchant_clean = t.merchant_clean AND r.status = 'confirmed'
            WHERE t.date >= ? AND t.date < ? AND t.transaction_type = 'expense'
            """,
            (start_key, end_key),
        ).fetchone()
        total_row = conn.execute(
            """
            SELECT COALESCE(SUM(ABS(amount)), 0) AS total
            FROM transactions
            WHERE date >= ? AND date < ? AND transaction_type = 'expense'
            """,
            (start_key, end_key),
        ).fetchone()
        expected_row = conn.execute(
            """
            SELECT COALESCE(SUM(expected_amount / CASE WHEN interval_months > 0 THEN interval_months ELSE 1 END), 0) AS total
            FROM recurring_rules
            WHERE status = 'confirmed'
            """
        ).fetchone()
        fixed_paid = round(float(fixed_paid_row["total"] or 0.0), 2)
        total_spent = round(float(total_row["total"] or 0.0), 2)
        fixed_expected = round(float(expected_row["total"] or fixed_paid), 2)
        return {
            "fixed_paid": fixed_paid,
            "fixed_expected": fixed_expected,
            "variable_spent": round(total_spent - fixed_paid, 2),
            "total_spent": total_spent,
            "unpaid_expected": round(max(fixed_expected - fixed_paid, 0.0), 2),
        }
    finally:
        conn.close()


def get_recurring_expense_candidates(year: int, month: int, lookback_months: int = 6) -> list[Dict[str, Any]]:
    if month < 1 or month > 12:
        raise ValueError("month must be between 1 and 12")
    cursor_year, cursor_month = int(year), int(month)
    for _ in range(max(int(lookback_months), 1)):
        cursor_month -= 1
        if cursor_month == 0:
            cursor_month = 12
            cursor_year -= 1
    start_key = f"{cursor_year:04d}-{cursor_month:02d}-01"
    current_start = f"{year:04d}-{month:02d}-01"
    if month == 12:
        current_end = f"{year + 1:04d}-01-01"
    else:
        current_end = f"{year:04d}-{month + 1:02d}-01"

    conn = get_connection()
    try:
        _ensure_moneycoach_feature_tables(conn)
        rule_rows = conn.execute(
            "SELECT merchant_clean, status, expected_amount, expected_day, category_id, interval_months FROM recurring_rules"
        ).fetchall()
        rules = {row["merchant_clean"]: dict(row) for row in rule_rows}
        rows = conn.execute(
            """
            SELECT
                t.merchant_clean,
                t.category_id,
                COALESCE(c.label, t.category_id) AS label,
                COUNT(DISTINCT strftime('%Y-%m', t.date)) AS occurrences,
                ROUND(AVG(ABS(t.amount)), 2) AS average_amount,
                (
                    SELECT ABS(t2.amount)
                    FROM transactions AS t2
                    WHERE t2.merchant_clean = t.merchant_clean
                      AND t2.date >= ? AND t2.date < ?
                      AND t2.transaction_type = 'expense'
                    ORDER BY t2.date DESC, t2.id DESC
                    LIMIT 1
                ) AS last_amount,
                MAX(t.date) AS last_seen,
                GROUP_CONCAT(strftime('%Y-%m', t.date)) AS month_keys,
                CAST(strftime('%d', MAX(t.date)) AS INTEGER) AS expected_day,
                EXISTS (
                    SELECT 1 FROM transactions AS tx
                    WHERE tx.merchant_clean = t.merchant_clean
                      AND tx.date >= ? AND tx.date < ?
                      AND tx.transaction_type = 'expense'
                ) AS paid_this_month
            FROM transactions AS t
            LEFT JOIN categories AS c ON c.id = t.category_id
            WHERE t.date >= ? AND t.date < ?
              AND t.transaction_type = 'expense'
              AND (t.category_id = 'subscriptions' OR ABS(t.amount) BETWEEN 3 AND 250)
            GROUP BY t.merchant_clean, t.category_id, label
            HAVING occurrences >= 2
            ORDER BY average_amount DESC, t.merchant_clean COLLATE NOCASE
            """,
            (start_key, current_start, current_start, current_end, start_key, current_start),
        ).fetchall()
        result = []
        for row in rows:
            rule = rules.get(row["merchant_clean"])
            if rule and rule.get("status") == "ignored":
                continue
            category_id_value = (rule.get("category_id") if rule and rule.get("category_id") else row["category_id"]) or "unknown"
            result.append(
                {
                    "merchant_clean": row["merchant_clean"],
                    "category_id": category_id_value,
                    "label": get_category_label(category_id_value),
                    "average_amount": float(
                        (rule.get("expected_amount") if rule and rule.get("expected_amount") is not None else row["average_amount"])
                        or 0.0
                    ),
                    "last_amount": float(row["last_amount"] or row["average_amount"] or 0.0),
                    "occurrences": int(row["occurrences"] or 0),
                    "last_seen": row["last_seen"],
                    "expected_day": int(
                        (rule.get("expected_day") if rule and rule.get("expected_day") is not None else row["expected_day"])
                        or 1
                    ),
                    "interval_months": int((rule.get("interval_months") if rule and rule.get("interval_months") else _infer_interval_months((row["month_keys"] or "").split(","))) or 1),
                    "frequency_label": _frequency_label(int((rule.get("interval_months") if rule and rule.get("interval_months") else _infer_interval_months((row["month_keys"] or "").split(","))) or 1)),
                    "monthly_equivalent": round(float((rule.get("expected_amount") if rule and rule.get("expected_amount") is not None else row["average_amount"]) or 0.0) / int((rule.get("interval_months") if rule and rule.get("interval_months") else _infer_interval_months((row["month_keys"] or "").split(","))) or 1), 2),
                    "paid_this_month": bool(row["paid_this_month"]),
                    "rule_status": rule.get("status") if rule else "auto",
                    "is_confirmed": bool(rule and rule.get("status") == "confirmed"),
                }
            )
        result.sort(
            key=lambda item: (
                0 if item["is_confirmed"] else 1,
                -float(item["monthly_equivalent"] or 0.0),
                item["merchant_clean"].lower(),
            )
        )
        return result
    finally:
        conn.close()
