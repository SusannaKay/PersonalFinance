"""Local spending analysis: comparisons, recurring costs, forecast and simulator data."""
from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, HTTPException, Query

from db import get_connection
from ..spending_analysis import analyze_month

router = APIRouter()


@router.get("/analysis/monthly")
def get_monthly_analysis(
    year: int = Query(ge=1900, le=9999), month: int = Query(ge=1, le=12)
) -> Dict[str, Any]:
    conn = get_connection()
    try:
        return analyze_month(conn, year, month)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        conn.close()
