"""Cached monthly AI overview payloads and behavior goals."""
from __future__ import annotations

import json
from typing import Any, Dict, Optional


def get_monthly_ai_overview(conn, year: int, month: int) -> Optional[Dict[str, Any]]:
    cur = conn.cursor()
    cur.execute(
        """
        SELECT insight, recap, checklist
        FROM monthly_ai_overview
        WHERE year = ? AND month = ?
        """,
        (year, month),
    )
    row = cur.fetchone()
    if not row:
        return None
    try:
        return {
            "insight": json.loads(row["insight"]),
            "recap": json.loads(row["recap"]),
            "checklist": json.loads(row["checklist"]),
        }
    except Exception:
        return None


def upsert_monthly_ai_overview(
    conn,
    year: int,
    month: int,
    insight: Dict[str, Any],
    recap: Dict[str, Any],
    checklist: Dict[str, Any],
) -> None:
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO monthly_ai_overview (year, month, insight, recap, checklist, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
        ON CONFLICT(year, month) DO UPDATE SET
            insight = excluded.insight,
            recap = excluded.recap,
            checklist = excluded.checklist,
            updated_at = CURRENT_TIMESTAMP
        """,
        (
            year,
            month,
            json.dumps(insight),
            json.dumps(recap),
            json.dumps(checklist),
        ),
    )
    conn.commit()


def upsert_behavior_goal(
    conn,
    year: int,
    month: int,
    goal_type: str,
    target_value: int,
    user_id: str = "default",
) -> None:
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO behavior_goals (user_id, year, month, goal_type, target_value, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
        ON CONFLICT(user_id, year, month, goal_type) DO UPDATE SET
            target_value = excluded.target_value,
            updated_at = CURRENT_TIMESTAMP
        """,
        (user_id, year, month, goal_type, int(target_value)),
    )
    conn.commit()


def get_behavior_goal(
    conn, year: int, month: int, goal_type: str, user_id: str = "default"
) -> Optional[int]:
    cur = conn.cursor()
    cur.execute(
        """
        SELECT target_value
        FROM behavior_goals
        WHERE user_id = ? AND year = ? AND month = ? AND goal_type = ?
        """,
        (user_id, year, month, goal_type),
    )
    row = cur.fetchone()
    if not row:
        return None
    try:
        return int(row["target_value"])
    except (TypeError, ValueError):
        return None
