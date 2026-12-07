"""Savings objectives and their contributions."""
from __future__ import annotations

from typing import Any, Dict, Optional

from . import _ensure_moneycoach_feature_tables, get_connection


def upsert_savings_objective(
    name: str,
    target_amount: float,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    account_keyword: Optional[str] = None,
    objective_id: Optional[int] = None,
) -> Dict[str, Any]:
    normalized_name = (name or "").strip()
    if not normalized_name:
        raise ValueError("name is required")
    target = float(target_amount)
    if target <= 0:
        raise ValueError("target_amount must be positive")
    conn = get_connection()
    try:
        _ensure_moneycoach_feature_tables(conn)
        cur = conn.cursor()
        if objective_id is not None:
            cur.execute(
                """
                UPDATE savings_objectives
                SET name = ?, target_amount = ?, start_date = ?, end_date = ?, account_keyword = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (normalized_name, target, start_date, end_date, account_keyword, int(objective_id)),
            )
            if cur.rowcount == 0:
                raise ValueError("Objective not found")
            saved_id = int(objective_id)
        else:
            cur.execute(
                """
                INSERT INTO savings_objectives (name, target_amount, start_date, end_date, account_keyword, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                """,
                (normalized_name, target, start_date, end_date, account_keyword),
            )
            saved_id = cur.lastrowid
        conn.commit()
        return {"id": saved_id, "name": normalized_name, "target_amount": target}
    finally:
        conn.close()


def get_savings_objectives() -> list[Dict[str, Any]]:
    conn = get_connection()
    try:
        _ensure_moneycoach_feature_tables(conn)
        rows = conn.execute(
            """
            SELECT id, name, target_amount, start_date, end_date, account_keyword
            FROM savings_objectives
            ORDER BY id DESC
            """
        ).fetchall()
        result = []
        for row in rows:
            keyword = (row["account_keyword"] or "").strip()
            contribution_row = conn.execute(
                "SELECT COALESCE(SUM(amount), 0) AS total FROM objective_contributions WHERE objective_id = ?",
                (row["id"],),
            ).fetchone()
            progress = float(contribution_row["total"] or 0.0) if contribution_row else 0.0
            if keyword:
                params: list[Any] = [f"%{keyword.lower()}%"]
                where = "LOWER(COALESCE(account, '')) LIKE ?"
                if row["start_date"]:
                    where += " AND date >= ?"
                    params.append(row["start_date"])
                if row["end_date"]:
                    where += " AND date <= ?"
                    params.append(row["end_date"])
                progress_row = conn.execute(
                    f"SELECT COALESCE(SUM(amount), 0) AS total FROM transactions WHERE {where}",
                    params,
                ).fetchone()
                progress += float(progress_row["total"] or 0.0) if progress_row else 0.0
            target = float(row["target_amount"] or 0.0)
            completion = min(max(progress / target, 0.0), 1.0) if target else 0.0
            result.append(
                {
                    "id": row["id"],
                    "name": row["name"],
                    "target_amount": target,
                    "start_date": row["start_date"],
                    "end_date": row["end_date"],
                    "account_keyword": row["account_keyword"],
                    "progress_amount": progress,
                    "remaining_amount": max(target - progress, 0.0),
                    "completion": completion,
                }
            )
        return result
    finally:
        conn.close()


def add_objective_contribution(objective_id: int, amount: float) -> Dict[str, Any]:
    contribution_amount = float(amount)
    if contribution_amount <= 0:
        raise ValueError("amount must be positive")
    conn = get_connection()
    try:
        _ensure_moneycoach_feature_tables(conn)
        objective = conn.execute(
            "SELECT id FROM savings_objectives WHERE id = ?",
            (int(objective_id),),
        ).fetchone()
        if objective is None:
            raise ValueError("Objective not found")
        cur = conn.execute(
            """
            INSERT INTO objective_contributions (objective_id, amount, created_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
            """,
            (int(objective_id), contribution_amount),
        )
        conn.commit()
        return {"id": cur.lastrowid, "objective_id": int(objective_id), "amount": contribution_amount}
    finally:
        conn.close()


def delete_savings_objective(objective_id: int) -> bool:
    conn = get_connection()
    try:
        _ensure_moneycoach_feature_tables(conn)
        cur = conn.cursor()
        cur.execute("DELETE FROM savings_objectives WHERE id = ?", (int(objective_id),))
        deleted = cur.rowcount > 0
        conn.commit()
        return deleted
    finally:
        conn.close()
