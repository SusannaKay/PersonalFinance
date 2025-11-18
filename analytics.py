"""Behavioral analytics helpers."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, Iterable, Tuple

ESSENTIALS_CATEGORIES = {
    "housing",
    "groceries",
    "health",
    "transport",
    "car",
    "pets",
    "subscriptions",
}
DISCRETIONARY_CATEGORIES = {"shopping", "entertainment", "travel"}
GROWTH_CATEGORIES = {"work", "investments", "health"}


def _month_range(year: int, month: int) -> Tuple[date, date]:
    start = date(year, month, 1)
    if month == 12:
        end = date(year + 1, 1, 1)
    else:
        end = date(year, month + 1, 1)
    return start, end


def _prev_month(year: int, month: int) -> Tuple[int, int]:
    if month == 1:
        return year - 1, 12
    return year, month - 1


def _parse_iso_date(value: str) -> date | None:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def _sum_by_categories(
    items: Iterable[Tuple[str, float]], category_ids: set[str]
) -> float:
    total = 0.0
    for cat_id, amount in items:
        if cat_id in category_ids and amount < 0:
            total += amount
    return float(total)


def compute_behavior_features(conn, year: int, month: int) -> Dict[str, Any]:
    """
    Compute behavioral metrics for the given month.
    """

    from_date, to_date = _month_range(year, month)
    from_key = from_date.isoformat()
    to_key = to_date.isoformat()

    cur = conn.cursor()
    cur.execute(
        """
        SELECT
            COALESCE(SUM(CASE WHEN amount < 0 THEN amount ELSE 0 END), 0.0) AS total_expenses,
            COALESCE(SUM(CASE WHEN amount > 0 THEN amount ELSE 0 END), 0.0) AS total_income
        FROM transactions
        WHERE date >= ? AND date < ?
        """,
        (from_key, to_key),
    )
    row = cur.fetchone() or (0.0, 0.0)
    total_expenses = float(row[0] or 0.0)
    total_income = float(row[1] or 0.0)
    net = float(total_income + total_expenses)

    cur.execute(
        """
        SELECT
            t.category_id,
            COALESCE(c.label, t.category_id) AS label,
            SUM(t.amount) AS amount_sum
        FROM transactions AS t
        LEFT JOIN categories AS c ON c.id = t.category_id
        WHERE t.date >= ? AND t.date < ?
        GROUP BY t.category_id, label
        """,
        (from_key, to_key),
    )
    by_category = [
        {
            "category_id": row[0],
            "label": row[1],
            "amount_sum": float(row[2] or 0.0),
        }
        for row in cur.fetchall()
    ]

    category_amounts = [(item["category_id"], item["amount_sum"]) for item in by_category]
    essentials_spent = _sum_by_categories(category_amounts, ESSENTIALS_CATEGORIES)
    discretionary_spent = _sum_by_categories(category_amounts, DISCRETIONARY_CATEGORIES)
    growth_spent = _sum_by_categories(category_amounts, GROWTH_CATEGORIES)

    cur.execute(
        """
        SELECT date, SUM(CASE WHEN amount < 0 THEN amount ELSE 0 END) AS spent
        FROM transactions
        WHERE date >= ? AND date < ?
        GROUP BY date
        """,
        (from_key, to_key),
    )
    daily_rows = cur.fetchall()

    days_with_any_spend = 0
    max_spend_day_amount = 0.0
    max_spend_day_date: str | None = None
    weekend_spent = 0.0
    weekday_spent = 0.0

    for day_str, spent_value in daily_rows:
        if not day_str:
            continue
        day = _parse_iso_date(day_str)
        if not day:
            continue
        spent = float(spent_value or 0.0)
        if day.weekday() >= 5:
            if spent < 0:
                weekend_spent += spent
        else:
            if spent < 0:
                weekday_spent += spent
        if spent < 0:
            days_with_any_spend += 1
            if spent <= max_spend_day_amount:
                max_spend_day_amount = spent
                max_spend_day_date = day.isoformat()

    total_days = (to_date - from_date).days
    zero_spend_days = max(total_days - days_with_any_spend, 0)

    prev_year, prev_month = _prev_month(year, month)
    prev_from, prev_to = _month_range(prev_year, prev_month)
    prev_from_key = prev_from.isoformat()
    prev_to_key = prev_to.isoformat()
    cur.execute(
        """
        SELECT
            COALESCE(SUM(CASE WHEN amount < 0 THEN amount ELSE 0 END), 0.0)
        FROM transactions
        WHERE date >= ? AND date < ?
        """,
        (prev_from_key, prev_to_key),
    )
    prev_expenses_row = cur.fetchone()
    previous_month_total_expenses = float(prev_expenses_row[0] or 0.0) if prev_expenses_row else 0.0

    cur.execute(
        """
        SELECT t.category_id, SUM(t.amount) AS amount_sum
        FROM transactions AS t
        WHERE t.date >= ? AND t.date < ?
        GROUP BY t.category_id
        """,
        (prev_from_key, prev_to_key),
    )
    prev_category_amounts = [(row[0], float(row[1] or 0.0)) for row in cur.fetchall()]
    previous_month_discretionary_spent = _sum_by_categories(
        prev_category_amounts, DISCRETIONARY_CATEGORIES
    )

    return {
        "total_expenses": total_expenses,
        "total_income": total_income,
        "net": net,
        "by_category": by_category,
        "buckets": {
            "essentials_spent": essentials_spent,
            "discretionary_spent": discretionary_spent,
            "growth_spent": growth_spent,
        },
        "days_with_any_spend": days_with_any_spend,
        "zero_spend_days": zero_spend_days,
        "max_spend_day_amount": float(max_spend_day_amount),
        "max_spend_day_date": max_spend_day_date,
        "weekend_spent": float(weekend_spent),
        "weekday_spent": float(weekday_spent),
        "previous_month_total_expenses": previous_month_total_expenses,
        "previous_month_discretionary_spent": previous_month_discretionary_spent,
    }
