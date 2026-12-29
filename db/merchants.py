"""Merchant-to-category rule lookup, inference, and manual overrides."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Optional

from . import (
    CATEGORIES,
    RULE_SOURCES,
    _clean_text,
    _ensure_category_exists,
    _ensure_override_table,
    _normalize_category,
    get_connection,
)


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
    try:
        cur = active_conn.cursor()
        _ensure_override_table(active_conn)
        _ensure_category_exists(cur, normalized_category)
        timestamp = datetime.now(timezone.utc).replace(tzinfo=None).isoformat()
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
