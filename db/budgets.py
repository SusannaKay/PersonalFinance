"""Monthly category budgets and the light budget-cut suggestion algorithm."""
from __future__ import annotations

from typing import Any, Dict

from . import (
    CATEGORIES,
    _ensure_category_exists,
    _normalize_category,
    get_category_label,
    get_connection,
)
from .movements import kind_sql, register_movement_kind


def upsert_category_budget(year: int, month: int, category_id: str, amount: float) -> Dict[str, Any]:
    if month < 1 or month > 12:
        raise ValueError("month must be between 1 and 12")
    normalized_category = category_id if category_id in CATEGORIES else _normalize_category(category_id)
    if normalized_category not in CATEGORIES:
        raise ValueError(f"Unknown category_id: {category_id}")
    budget_amount = float(amount)
    if budget_amount < 0:
        raise ValueError("budget amount cannot be negative")

    conn = get_connection()
    try:
        cur = conn.cursor()
        _ensure_category_exists(cur, normalized_category)
        cur.execute(
            """
            INSERT INTO category_budgets (year, month, category_id, amount, created_at, updated_at)
            VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            ON CONFLICT(year, month, category_id) DO UPDATE SET
                amount = excluded.amount,
                updated_at = CURRENT_TIMESTAMP
            """,
            (int(year), int(month), normalized_category, budget_amount),
        )
        conn.commit()
        return {
            "year": int(year),
            "month": int(month),
            "category_id": normalized_category,
            "label": get_category_label(normalized_category),
            "budget": budget_amount,
        }
    finally:
        conn.close()


def delete_category_budget(year: int, month: int, category_id: str) -> bool:
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            "DELETE FROM category_budgets WHERE year = ? AND month = ? AND category_id = ?",
            (int(year), int(month), category_id),
        )
        deleted = cur.rowcount > 0
        conn.commit()
        return deleted
    finally:
        conn.close()


def get_monthly_budgets_with_actuals(year: int, month: int) -> list[Dict[str, Any]]:
    if month < 1 or month > 12:
        raise ValueError("month must be between 1 and 12")
    start_key = f"{year:04d}-{month:02d}-01"
    if month == 12:
        end_key = f"{year + 1:04d}-01-01"
    else:
        end_key = f"{year:04d}-{month + 1:02d}-01"
    conn = get_connection()
    try:
        register_movement_kind(conn)
        # "saved" counts here: a budget on savings tracks the money set aside.
        rows = conn.execute(
            f"""
            WITH actuals AS (
                SELECT category_id, ABS(COALESCE(SUM(amount), 0)) AS actual
                FROM transactions
                WHERE date >= ? AND date < ? AND {kind_sql()} IN ('spend', 'saved')
                GROUP BY category_id
            )
            SELECT
                b.category_id,
                COALESCE(c.label, b.category_id) AS label,
                b.amount AS budget,
                COALESCE(a.actual, 0) AS actual
            FROM category_budgets AS b
            LEFT JOIN categories AS c ON c.id = b.category_id
            LEFT JOIN actuals AS a ON a.category_id = b.category_id
            WHERE b.year = ? AND b.month = ?
            ORDER BY actual DESC, b.amount DESC, label COLLATE NOCASE
            """,
            (start_key, end_key, int(year), int(month)),
        ).fetchall()
        result = []
        for row in rows:
            budget = float(row["budget"] or 0.0)
            actual = float(row["actual"] or 0.0)
            remaining = budget - actual
            completion = actual / budget if budget else 0.0
            if completion >= 1:
                status = "over"
            elif completion >= 0.8:
                status = "watch"
            else:
                status = "on_track"
            result.append(
                {
                    "category_id": row["category_id"],
                    "label": row["label"],
                    "budget": budget,
                    "actual": actual,
                    "remaining": remaining,
                    "completion": completion,
                    "status": status,
                }
            )
        return result
    finally:
        conn.close()


_LIGHT_CUT_PRIORITY = {
    "ristoranti-delivery": 1,
    "restaurants": 1,
    "shopping": 2,
    "entertainment": 3,
    "travel": 4,
    "tabacchi": 5,
    "car": 8,
    "transport": 8,
    "groceries": 9,
    "health": 20,
    "subscriptions": 30,
    "housing": 40,
}
_DISCRETIONARY_CATEGORIES = {"restaurants", "ristoranti-delivery", "shopping", "entertainment", "travel", "tabacchi"}
_PROTECTED_CATEGORIES = {"subscriptions", "housing", "health"}


def _budget_cut_difficulty(cut_amount: float, current_budget: float) -> str:
    ratio = cut_amount / current_budget if current_budget else 0.0
    if ratio <= 0.20:
        return "facile"
    if ratio <= 0.35:
        return "medio"
    return "forte"


def _budget_cut_reason(category_id: str, actual: float, budget: float) -> str:
    label = get_category_label(category_id)
    if category_id in _DISCRETIONARY_CATEGORIES:
        return f"{label} è una categoria variabile: di solito piccoli tagli sono più facili da applicare."
    if actual < budget:
        return f"{label} ha margine rispetto al budget impostato."
    return f"{label} può contribuire al target, ma con taglio prudente."


def suggest_budget_cuts(
    source_year: int,
    source_month: int,
    target_year: int,
    target_month: int,
    target_total: float,
) -> Dict[str, Any]:
    if target_month < 1 or target_month > 12 or source_month < 1 or source_month > 12:
        raise ValueError("month must be between 1 and 12")
    target = float(target_total)
    if target <= 0:
        raise ValueError("target_total must be positive")

    start_key = f"{source_year:04d}-{source_month:02d}-01"
    end_key = f"{source_year + 1:04d}-01-01" if source_month == 12 else f"{source_year:04d}-{source_month + 1:02d}-01"
    conn = get_connection()
    try:
        register_movement_kind(conn)
        rows = conn.execute(
            f"""
            SELECT t.category_id, COALESCE(c.label, t.category_id) AS label, ABS(SUM(t.amount)) AS actual
            FROM transactions AS t
            LEFT JOIN categories AS c ON c.id = t.category_id
            WHERE t.date >= ? AND t.date < ? AND {kind_sql("t")} = 'spend'
            GROUP BY t.category_id, label
            ORDER BY actual DESC
            """,
            (start_key, end_key),
        ).fetchall()
    finally:
        conn.close()
    budget_rows = [
        {
            "category_id": row["category_id"],
            "label": row["label"],
            "budget": round(abs(float(row["actual"] or 0.0)), 2),
            "actual": round(abs(float(row["actual"] or 0.0)), 2),
            "remaining": 0.0,
            "completion": 1.0,
            "status": "watch",
        }
        for row in rows
    ]
    if not budget_rows:
        budget_rows = get_monthly_budgets_with_actuals(target_year, target_month)

    current_total = round(sum(float(row.get("budget") or 0.0) for row in budget_rows), 2)
    cut_needed = round(max(current_total - target, 0.0), 2)
    if cut_needed <= 0:
        return {
            "source_year": source_year,
            "source_month": source_month,
            "target_year": target_year,
            "target_month": target_month,
            "target_total": target,
            "current_budget_total": current_total,
            "cut_needed": 0.0,
            "projected_total_after_cuts": current_total,
            "suggestions": [],
            "message": "Il budget attuale è già entro il target richiesto.",
        }

    candidates = []
    for row in budget_rows:
        category_id = row["category_id"]
        budget = float(row.get("budget") or 0.0)
        if budget <= 0 or category_id in _PROTECTED_CATEGORIES:
            continue
        max_pct = 0.20 if category_id in _DISCRETIONARY_CATEGORIES else 0.10
        max_cut = round(budget * max_pct, 2)
        if max_cut <= 0:
            continue
        candidates.append(
            {
                "row": row,
                "priority": _LIGHT_CUT_PRIORITY.get(category_id, 10),
                "max_cut": max_cut,
            }
        )
    candidates.sort(key=lambda item: (item["priority"], -float(item["row"].get("budget") or 0.0)))
    discretionary_candidates = [item for item in candidates if item["row"]["category_id"] in _DISCRETIONARY_CATEGORIES]
    if sum(float(item["max_cut"] or 0.0) for item in discretionary_candidates) >= cut_needed:
        candidates = discretionary_candidates

    suggestions = []
    total_capacity = round(sum(float(candidate["max_cut"] or 0.0) for candidate in candidates), 2)
    allocated = 0.0
    for index, candidate in enumerate(candidates):
        row = candidate["row"]
        current_budget = round(float(row.get("budget") or 0.0), 2)
        if total_capacity <= 0:
            cut_amount = 0.0
        elif cut_needed <= total_capacity:
            if index == len(candidates) - 1:
                cut_amount = round(cut_needed - allocated, 2)
            else:
                cut_amount = round(cut_needed * (float(candidate["max_cut"]) / total_capacity), 2)
        else:
            cut_amount = round(float(candidate["max_cut"]), 2)
        cut_amount = round(min(cut_amount, float(candidate["max_cut"]), current_budget), 2)
        if cut_amount <= 0:
            continue
        allocated = round(allocated + cut_amount, 2)
        suggested_budget = round(current_budget - cut_amount, 2)
        suggestions.append(
            {
                "category_id": row["category_id"],
                "label": row.get("label") or get_category_label(row["category_id"]),
                "current_budget": current_budget,
                "actual_spent": round(float(row.get("actual") or 0.0), 2),
                "cut_amount": cut_amount,
                "suggested_budget": suggested_budget,
                "difficulty": _budget_cut_difficulty(cut_amount, current_budget),
                "reason": _budget_cut_reason(row["category_id"], float(row.get("actual") or 0.0), current_budget),
            }
        )
    achieved_cut = round(sum(item["cut_amount"] for item in suggestions), 2)
    projected = round(current_total - achieved_cut, 2)
    return {
        "source_year": source_year,
        "source_month": source_month,
        "target_year": target_year,
        "target_month": target_month,
        "target_total": target,
        "current_budget_total": current_total,
        "cut_needed": cut_needed,
        "projected_total_after_cuts": projected,
        "remaining_gap": round(max(projected - target, 0.0), 2),
        "suggestions": suggestions,
        "message": "Tagli leggeri proposti sulle categorie più variabili." if suggestions else "Non ho trovato tagli leggeri applicabili: serve rivedere il target o impostare altri budget.",
    }


def apply_budget_cut_suggestions(
    source_year: int,
    source_month: int,
    target_year: int,
    target_month: int,
    target_total: float,
) -> Dict[str, Any]:
    plan = suggest_budget_cuts(source_year, source_month, target_year, target_month, target_total)
    for item in plan["suggestions"]:
        upsert_category_budget(target_year, target_month, item["category_id"], item["suggested_budget"])
    plan["applied"] = True
    return plan
