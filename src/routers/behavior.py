"""Behavior metrics, cached monthly AI overview + checklist, and monthly recap. The AI parts stay off unless configured."""
from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, HTTPException

from analytics import build_monthly_recap_input, compute_behavior_features, compute_behavior_trend
from db import (
    get_connection,
    get_monthly_ai_overview as db_get_monthly_ai_overview,
    upsert_behavior_goal,
    upsert_monthly_ai_overview,
)
from ..api_shared import _month_range, _next_year_month
from ..schemas import (
    BehaviorInsights,
    BehaviorInsightsExtended,
    MonthlyAIOverviewResponse,
    MonthlyChecklistBlock,
    MonthlyChecklistUpdate,
    MonthlyRecapResponse,
)

router = APIRouter()


@router.get("/behavior/monthly")
def get_monthly_behavior(year: int, month: int) -> dict[str, Any]:
    if month < 1 or month > 12:
        raise HTTPException(status_code=400, detail="month must be between 1 and 12")
    try:
        _month_range(year, month)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    conn = get_connection()
    try:
        return compute_behavior_features(conn, year, month)
    finally:
        conn.close()


@router.get("/behavior/monthly/insights", response_model=BehaviorInsights)
def get_monthly_behavior_insights(year: int, month: int) -> BehaviorInsights:
    if month < 1 or month > 12:
        raise HTTPException(status_code=400, detail="month must be between 1 and 12")
    try:
        _month_range(year, month)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    conn = get_connection()
    try:
        features = compute_behavior_features(conn, year, month)
    finally:
        conn.close()

    insights = {
        "summary": "Analisi AI disattivata: usa la pagina Analisi.",
        "patterns": [],
        "suggestions": [],
    }
    return BehaviorInsights(
        year=year,
        month=month,
        features=features,
        insights=insights,
    )


@router.get("/behavior/insights-completi", response_model=BehaviorInsightsExtended)
def get_behavior_insights_completi(year: int, month: int) -> BehaviorInsightsExtended:
    if month < 1 or month > 12:
        raise HTTPException(status_code=400, detail="month must be between 1 and 12")
    try:
        _month_range(year, month)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    conn = get_connection()
    try:
        features = compute_behavior_features(conn, year, month)
        trend = compute_behavior_trend(conn, year, month, window_months=3)
    finally:
        conn.close()

    insights = {
        "summary": "Analisi AI disattivata: usa la pagina Analisi.",
        "patterns": [],
        "suggestions": [],
    }
    return BehaviorInsightsExtended(
        year=year,
        month=month,
        features=features,
        trend=trend,
        insights=insights,
    )


@router.get("/behavior/monthly/ai-overview", response_model=MonthlyAIOverviewResponse)
def get_monthly_ai_overview(year: int, month: int, force_refresh: bool = False) -> MonthlyAIOverviewResponse:
    if month < 1 or month > 12:
        raise HTTPException(status_code=400, detail="month must be between 1 and 12")
    try:
        _month_range(year, month)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    def _with_zero_target(insight: Dict[str, Any]) -> Dict[str, Any]:
        insight = dict(insight or {})
        target = insight.get("zero_spend_days_target_next_month")
        try:
            insight["zero_spend_days_target_next_month"] = int(target)
        except (TypeError, ValueError):
            insight["zero_spend_days_target_next_month"] = 0
        return insight

    conn = get_connection()
    try:
        if not force_refresh:
            saved = db_get_monthly_ai_overview(conn, year, month)
            if saved is not None:
                saved_insight = _with_zero_target(saved["insight"])
                if "zero_spend_days_target_next_month" in saved["insight"]:
                    next_year, next_month = _next_year_month(year, month)
                    upsert_behavior_goal(
                        conn,
                        next_year,
                        next_month,
                        "zero_spend_days",
                        saved_insight.get("zero_spend_days_target_next_month", 0),
                    )
                checklist = saved.get("checklist") or {
                    "micro_actions_done": [False] * len(saved_insight.get("micro_actions", [])),
                    "focus_done": [False] * len(saved["recap"].get("focus_next_month", [])),
                }
                return {
                    "year": year,
                    "month": month,
                    "insight": saved_insight,
                    "recap": saved["recap"],
                    "checklist": checklist,
                }

        recap_input = build_monthly_recap_input(conn, year, month)
        # Import qui: openai serve solo se si usa davvero questa funzione.
        from ..ai_monthly_overview import generate_monthly_overview

        overview = generate_monthly_overview(recap_input)
        normalized_insight = _with_zero_target(overview["insight"])
        next_year, next_month = _next_year_month(year, month)
        upsert_behavior_goal(
            conn,
            next_year,
            next_month,
            "zero_spend_days",
            normalized_insight.get("zero_spend_days_target_next_month", 0),
        )
        checklist = overview.get("checklist") or {
            "micro_actions_done": [False] * len(overview["insight"].get("micro_actions", [])),
            "focus_done": [False] * len(overview["recap"].get("focus_next_month", [])),
        }

        upsert_monthly_ai_overview(
            conn,
            year,
            month,
            normalized_insight,
            overview["recap"],
            checklist,
        )

        return {
            "year": year,
            "month": month,
            "insight": normalized_insight,
            "recap": overview["recap"],
            "checklist": checklist,
        }
    finally:
        conn.close()



@router.patch("/behavior/monthly/ai-overview/checklist", response_model=MonthlyChecklistBlock)
def update_monthly_ai_checklist(year: int, month: int, payload: MonthlyChecklistUpdate) -> MonthlyChecklistBlock:
    if month < 1 or month > 12:
        raise HTTPException(status_code=400, detail="month must be between 1 and 12")
    try:
        _month_range(year, month)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    conn = get_connection()
    try:
        record = db_get_monthly_ai_overview(conn, year, month)
        if record is None:
            record = {
                "insight": {"summary_short": "", "patterns": [], "micro_actions": []},
                "recap": {
                    "title": "",
                    "summary": "",
                    "wins": [],
                    "watchouts": [],
                    "focus_next_month": [],
                    "recap_markdown": "",
                },
                "checklist": {"micro_actions_done": [], "focus_done": []},
            }

        checklist = {
            "micro_actions_done": payload.micro_actions_done,
            "focus_done": payload.focus_done,
        }
        upsert_monthly_ai_overview(
            conn,
            year,
            month,
            record["insight"],
            record["recap"],
            checklist,
        )

        return checklist
    finally:
        conn.close()


@router.get("/behavior/monthly/recap", response_model=MonthlyRecapResponse)
def get_monthly_recap(year: int, month: int) -> MonthlyRecapResponse:
    if month < 1 or month > 12:
        raise HTTPException(status_code=400, detail="month must be between 1 and 12")
    try:
        _month_range(year, month)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    conn = get_connection()
    try:
        recap_input = build_monthly_recap_input(conn, year, month)
    finally:
        conn.close()

    from ..ai_monthly_recap import generate_monthly_recap

    recap = generate_monthly_recap(recap_input)
    return MonthlyRecapResponse(
        year=year,
        month=month,
        recap_input=recap_input,
        recap=recap,
    )
