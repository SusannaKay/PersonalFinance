"""Behavioral analytics helpers."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Dict, Iterable, List, Tuple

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


def previous_month(year: int, month: int) -> Tuple[int, int]:
    """Return the previous (year, month) pair."""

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
    has_transaction_type = any(
        row[1] == "transaction_type" for row in cur.execute("PRAGMA table_info(transactions)")
    )
    expense_condition = "transaction_type = 'expense'" if has_transaction_type else "amount < 0"
    income_condition = "transaction_type = 'income'" if has_transaction_type else "amount > 0"
    cur.execute(
        f"""
        SELECT
            COALESCE(SUM(CASE WHEN {expense_condition} THEN amount ELSE 0 END), 0.0) AS total_expenses,
            COALESCE(SUM(CASE WHEN {income_condition} THEN amount ELSE 0 END), 0.0) AS total_income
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
        f"""
        SELECT date, SUM(CASE WHEN {expense_condition} THEN amount ELSE 0 END) AS spent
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

    prev_year, prev_month = previous_month(year, month)
    prev_from, prev_to = _month_range(prev_year, prev_month)
    prev_from_key = prev_from.isoformat()
    prev_to_key = prev_to.isoformat()
    cur.execute(
        f"""
        SELECT
            COALESCE(SUM(CASE WHEN {expense_condition} THEN amount ELSE 0 END), 0.0)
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


def compute_behavior_trend(
    conn,
    year: int,
    month: int,
    window_months: int = 3,
) -> Dict[str, Any]:
    """Compute rolling averages and deltas for a 3-month behavioral window."""

    if window_months <= 0:
        raise ValueError("window_months must be >= 1")

    months_window: List[Tuple[int, int]] = []
    cursor_year, cursor_month = year, month
    for _ in range(window_months):
        months_window.append((cursor_year, cursor_month))
        cursor_year, cursor_month = previous_month(cursor_year, cursor_month)
    months_window.reverse()

    months: List[Dict[str, Any]] = []
    for window_year, window_month in months_window:
        features = compute_behavior_features(conn, window_year, window_month)
        months.append(
            {
                "year": window_year,
                "month": window_month,
                "features": features,
            }
        )

    def _avg(values: List[float]) -> float:
        return float(sum(values) / len(values)) if values else 0.0

    total_expenses_values = [float(m["features"].get("total_expenses", 0.0)) for m in months]
    discretionary_values = [
        float(m["features"].get("buckets", {}).get("discretionary_spent", 0.0))
        for m in months
    ]
    essentials_values = [
        float(m["features"].get("buckets", {}).get("essentials_spent", 0.0))
        for m in months
    ]
    growth_values = [
        float(m["features"].get("buckets", {}).get("growth_spent", 0.0))
        for m in months
    ]

    avg_total_expenses = _avg(total_expenses_values)
    avg_discretionary_spent = _avg(discretionary_values)
    avg_essentials_spent = _avg(essentials_values)
    avg_growth_spent = _avg(growth_values)

    current_features = months[-1]["features"] if months else {}
    current_total_expenses = float(current_features.get("total_expenses", 0.0))
    current_discretionary = float(
        current_features.get("buckets", {}).get("discretionary_spent", 0.0)
    )
    current_essentials = float(
        current_features.get("buckets", {}).get("essentials_spent", 0.0)
    )
    current_growth = float(current_features.get("buckets", {}).get("growth_spent", 0.0))

    return {
        "window_months": window_months,
        "months": months,
        "aggregates": {
            "avg_total_expenses": avg_total_expenses,
            "avg_discretionary_spent": avg_discretionary_spent,
            "avg_essentials_spent": avg_essentials_spent,
            "avg_growth_spent": avg_growth_spent,
            "delta_current_vs_avg": {
                "total_expenses": current_total_expenses - avg_total_expenses,
                "discretionary_spent": current_discretionary - avg_discretionary_spent,
                "essentials_spent": current_essentials - avg_essentials_spent,
                "growth_spent": current_growth - avg_growth_spent,
            },
        },
    }


def compute_monthly_summary(conn, year: int, month: int) -> Dict[str, Any]:
    """
    Aggregate income/expenses, categories, tags and top merchants for a month.
    """

    start_date, end_date = _month_range(year, month)
    from_key = start_date.isoformat()
    to_key = end_date.isoformat()
    cur = conn.cursor()

    has_type_column = any(
        row[1] == "transaction_type" for row in cur.execute("PRAGMA table_info(transactions)")
    )
    spending_condition = "transaction_type = 'expense'" if has_type_column else "amount < 0"
    income_condition = "transaction_type = 'income'" if has_type_column else "amount > 0"

    cur.execute(
        f"""
        SELECT
            COALESCE(SUM(CASE WHEN {income_condition} THEN amount ELSE 0 END), 0.0) AS total_income,
            COALESCE(SUM(CASE WHEN {spending_condition} THEN amount ELSE 0 END), 0.0) AS total_expenses
        FROM transactions
        WHERE date >= ? AND date < ?
        """,
        (from_key, to_key),
    )
    income_row = cur.fetchone() or (0.0, 0.0)
    total_income = float(income_row[0] or 0.0)
    total_expenses = float(income_row[1] or 0.0)
    net = float(total_income + total_expenses)

    cur.execute(
        f"""
        SELECT COUNT(DISTINCT date)
        FROM transactions
        WHERE date >= ? AND date < ? AND {spending_condition}
        """,
        (from_key, to_key),
    )
    spending_days_row = cur.fetchone()
    spending_days = int(spending_days_row[0] or 0) if spending_days_row else 0
    days_in_month = (end_date - start_date).days
    zero_spend_days = max(days_in_month - spending_days, 0)
    avg_spent_per_spending_day = (
        abs(total_expenses) / spending_days if spending_days else 0.0
    )
    estimated_zero_spend_saving = zero_spend_days * avg_spent_per_spending_day

    cur.execute(
        f"""
        SELECT
            substr(t.date, 1, 10) AS date_only,
            SUM(ABS(t.amount)) AS total_spent
        FROM transactions AS t
        WHERE t.date >= ? AND t.date < ? AND {spending_condition}
        GROUP BY date_only
        ORDER BY date_only
        """,
        (from_key, to_key),
    )
    daily_expense_rows = cur.fetchall()
    expenses_by_date = {
        row[0]: float(row[1] or 0.0) for row in daily_expense_rows if row[0]
    }

    cur.execute(
        f"""
        SELECT
            substr(t.date, 1, 10) AS date_only,
            SUM(CASE WHEN {income_condition} OR {spending_condition} THEN t.amount ELSE 0 END) AS net_amount
        FROM transactions AS t
        WHERE t.date >= ? AND t.date < ?
        GROUP BY date_only
        ORDER BY date_only
        """,
        (from_key, to_key),
    )
    daily_net_rows = cur.fetchall()
    net_by_date = {
        row[0]: float(row[1] or 0.0) for row in daily_net_rows if row[0]
    }

    daily_expenses = []
    daily_net = []
    for day_offset in range(days_in_month):
        day = start_date + timedelta(days=day_offset)
        day_key = day.isoformat()
        daily_expenses.append(
            {
                "date": day_key,
                "amount": float(expenses_by_date.get(day_key, 0.0)),
            }
        )
        daily_net.append(
            {
                "date": day_key,
                "amount": float(net_by_date.get(day_key, 0.0)),
            }
        )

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
        ORDER BY ABS(amount_sum) DESC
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

    cur.execute(
        """
        SELECT
            tg.name,
            SUM(t.amount) AS amount_sum
        FROM transactions AS t
        JOIN transaction_tags AS tt ON tt.transaction_id = t.id
        JOIN tags AS tg ON tg.id = tt.tag_id
        WHERE t.date >= ? AND t.date < ?
        GROUP BY tg.name
        ORDER BY ABS(amount_sum) DESC
        """,
        (from_key, to_key),
    )
    by_tag = [
        {
            "tag": row[0],
            "amount_sum": float(row[1] or 0.0),
        }
        for row in cur.fetchall()
    ]

    cur.execute(
        """
        SELECT
            merchant_clean,
            SUM(amount) AS total_spent,
            COUNT(*) AS transactions_count
        FROM transactions
        WHERE amount < 0 AND date >= ? AND date < ?
        GROUP BY merchant_clean
        ORDER BY ABS(total_spent) DESC
        LIMIT 5
        """,
        (from_key, to_key),
    )
    top_merchants = [
        {
            "merchant_clean": row[0],
            "total_spent": float(row[1] or 0.0),
            "transactions_count": int(row[2] or 0),
        }
        for row in cur.fetchall()
    ]

    return {
        "year": year,
        "month": month,
        "total_income": total_income,
        "total_expenses": total_expenses,
        "net": net,
        "by_category": by_category,
        "by_tag": by_tag,
        "top_merchants": top_merchants,
        "spending_days": spending_days,
        "zero_spend_days": zero_spend_days,
        "estimated_zero_spend_saving": estimated_zero_spend_saving,
        "daily_expenses": daily_expenses,
        "daily_net": daily_net,
    }


def build_monthly_recap_input(conn, year: int, month: int) -> Dict[str, Any]:
    """
    Build the bundle passed to the LLM for the Level 4 recap feature.
    """

    behavior_features = compute_behavior_features(conn, year, month)
    trend = compute_behavior_trend(conn, year, month, window_months=3)
    monthly_summary = compute_monthly_summary(conn, year, month)

    return {
        "year": year,
        "month": month,
        "behavior_features": behavior_features,
        "trend_3m": trend,
        "monthly_summary": monthly_summary,
    }
