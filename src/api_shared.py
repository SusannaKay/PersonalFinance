"""Helpers shared by the routers: month ranges, date parsing, category checks and the output folder.

Invalid input raises HTTPException here, while the db layer raises ValueError.
"""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Optional

import pandas as pd
from fastapi import HTTPException

from db import category_exists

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
