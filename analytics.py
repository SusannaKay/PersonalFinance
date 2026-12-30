"""Monthly summary: totals, categories, top merchants and daily amounts."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Dict, Tuple

from db import kind_sql, register_movement_kind

EXCLUDED_EXAMPLES = 10

def _month_range(year: int, month: int) -> Tuple[date, date]:
    start = date(year, month, 1)
    if month == 12:
        end = date(year + 1, 1, 1)
    else:
        end = date(year, month + 1, 1)
    return start, end


def compute_monthly_summary(conn, year: int, month: int) -> Dict[str, Any]:
    """
    Aggregate income, expenses, categories and top merchants for a month.

    Transfers between own accounts and money set aside are neither income nor
    expenses: they are reported apart, in `excluded`.
    """

    start_date, end_date = _month_range(year, month)
    from_key = start_date.isoformat()
    to_key = end_date.isoformat()
    cur = conn.cursor()

    register_movement_kind(conn)
    kind = kind_sql()
    spending_condition = f"{kind} = 'spend'"
    income_condition = f"{kind} = 'income'"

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
        f"""
        SELECT
            t.category_id,
            COALESCE(c.label, t.category_id) AS label,
            SUM(t.amount) AS amount_sum
        FROM transactions AS t
        LEFT JOIN categories AS c ON c.id = t.category_id
        WHERE t.date >= ? AND t.date < ? AND {kind_sql("t")} IN ('spend', 'income', 'refund')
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
        f"""
        SELECT
            merchant_clean,
            SUM(amount) AS total_spent,
            COUNT(*) AS transactions_count
        FROM transactions
        WHERE {spending_condition} AND date >= ? AND date < ?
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

    cur.execute(
        f"""
        SELECT date, merchant_clean, ABS(amount), {kind} AS kind
        FROM transactions
        WHERE amount < 0 AND date >= ? AND date < ? AND {kind} IN ('transfer', 'saved')
        ORDER BY date, id
        """,
        (from_key, to_key),
    )
    left_out = cur.fetchall()
    transfers = [row for row in left_out if row[3] == "transfer"]
    excluded = {
        "transfers_count": len(transfers),
        "transfers_total": round(sum(row[2] for row in transfers), 2),
        "transfers": [
            {"date": str(row[0])[:10], "merchant": row[1] or "Movimento", "amount": round(row[2], 2)}
            for row in transfers[:EXCLUDED_EXAMPLES]
        ],
        "saved_total": round(sum(row[2] for row in left_out if row[3] == "saved"), 2),
    }

    return {
        "year": year,
        "month": month,
        "total_income": total_income,
        "total_expenses": total_expenses,
        "net": net,
        "by_category": by_category,
        "top_merchants": top_merchants,
        "spending_days": spending_days,
        "zero_spend_days": zero_spend_days,
        "estimated_zero_spend_saving": estimated_zero_spend_saving,
        "daily_expenses": daily_expenses,
        "daily_net": daily_net,
        "excluded": excluded,
    }
