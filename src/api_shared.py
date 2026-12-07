"""Cross-router helpers and shared config for the FastAPI app: date/month range utilities, category/tag input normalization (HTTP-facing, so these raise HTTPException on invalid input rather than the ValueError the db layer uses), and the output/report directory."""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import List, Optional

import pandas as pd
from fastapi import HTTPException

from db import category_exists, get_connection

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = Path("output")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def _safe_value(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, float) and pd.isna(value):
        return None
    return str(value)


def _month_range(year: int, month: int) -> tuple[date, date]:
    start = date(year, month, 1)
    if month == 12:
        end = date(year + 1, 1, 1)
    else:
        end = date(year, month + 1, 1)
    return start, end


def _next_year_month(year: int, month: int) -> tuple[int, int]:
    if month == 12:
        return year + 1, 1
    return year, month + 1


def _parse_date(value: object) -> Optional[date]:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def _normalize_category_id(category_id: str) -> str:
    if category_id is None:
        raise HTTPException(status_code=400, detail="category_id is required")
    normalized = category_id.strip()
    if not normalized:
        raise HTTPException(status_code=400, detail="category_id cannot be empty")
    if not category_exists(normalized):
        raise HTTPException(status_code=400, detail=f"Unknown category_id: {category_id}")
    return normalized


def _normalize_tag(tag: str) -> str:
    if tag is None:
        raise HTTPException(status_code=400, detail="tag is required")
    normalized = tag.strip()
    if not normalized:
        raise HTTPException(status_code=400, detail="tag is required")
    return normalized


def _get_transaction_tags(transaction_id: int) -> List[str]:
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT tg.name
            FROM transaction_tags AS tt
            JOIN tags AS tg ON tg.id = tt.tag_id
            WHERE tt.transaction_id = ?
            ORDER BY tg.name COLLATE NOCASE
            """,
            (transaction_id,),
        )
        return [row[0] for row in cur.fetchall()]
    finally:
        conn.close()

