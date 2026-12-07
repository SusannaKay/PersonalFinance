"""Behavior insights, cached monthly AI overview + checklist, monthly recap, and the Money Coach (Hermes) endpoint."""
from __future__ import annotations

import json
import os
import subprocess
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException

from analytics import build_monthly_recap_input, compute_behavior_features, compute_behavior_trend
from db import (
    get_behavior_goal,
    get_connection,
    get_fixed_variable_breakdown,
    get_monthly_ai_overview as db_get_monthly_ai_overview,
    get_monthly_budgets_with_actuals,
    get_recurring_expense_candidates,
    get_savings_objectives,
    init_db,
    upsert_behavior_goal,
    upsert_monthly_ai_overview,
)
from ..ai_monthly_overview import generate_monthly_overview
from ..ai_monthly_recap import generate_monthly_recap
from ..api_shared import OUTPUT_DIR, PROJECT_ROOT, _month_range, _next_year_month
from ..schemas import (
    BehaviorInsights,
    BehaviorInsightsExtended,
    MoneyCoachRequest,
    MoneyCoachResponse,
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
        "summary": "Analisi AI diretta disattivata: usa Money Coach Hermes dalla dashboard.",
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
        "summary": "Analisi AI diretta disattivata: usa Money Coach Hermes dalla dashboard.",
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

    recap = generate_monthly_recap(recap_input)
    return MonthlyRecapResponse(
        year=year,
        month=month,
        recap_input=recap_input,
        recap=recap,
    )



def _ensure_money_coach_table(conn) -> None:
    """Deprecated: the money_coach_runs table is now created by init_db().
    Kept as a thin alias for existing defensive call sites; `conn` is unused.
    """
    init_db()


def _latest_money_coach_runs(conn, limit: int = 5) -> List[Dict[str, Any]]:
    _ensure_money_coach_table(conn)
    rows = conn.execute(
        """
        SELECT year, month, note, response, created_at
        FROM money_coach_runs
        ORDER BY id DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [dict(row) for row in rows]


def _build_money_coach_snapshot(conn, year: int, month: int, note: Optional[str]) -> Dict[str, Any]:
    recap_input = build_monthly_recap_input(conn, year, month)
    start_date, end_date = _month_range(year, month)
    from_key = start_date.isoformat()
    to_key = end_date.isoformat()
    cur = conn.cursor()
    recent_transactions = [
        dict(row)
        for row in cur.execute(
            """
            SELECT date, merchant_clean, merchant_raw, amount, category_id, transaction_type, source
            FROM transactions
            WHERE date >= ? AND date < ?
            ORDER BY date DESC, id DESC
            LIMIT 80
            """,
            (from_key, to_key),
        ).fetchall()
    ]
    merchant_watchlist = [
        dict(row)
        for row in cur.execute(
            """
            SELECT merchant_clean, COUNT(*) AS transactions_count, ROUND(SUM(amount), 2) AS amount_sum
            FROM transactions
            WHERE date >= ? AND date < ? AND transaction_type = 'expense'
            GROUP BY merchant_clean
            HAVING transactions_count >= 2 OR ABS(amount_sum) >= 50
            ORDER BY ABS(amount_sum) DESC
            LIMIT 20
            """,
            (from_key, to_key),
        ).fetchall()
    ]
    category_details = [
        dict(row)
        for row in cur.execute(
            """
            SELECT category_id, transaction_type, COUNT(*) AS transactions_count, ROUND(SUM(amount), 2) AS amount_sum
            FROM transactions
            WHERE date >= ? AND date < ?
            GROUP BY category_id, transaction_type
            ORDER BY ABS(amount_sum) DESC
            LIMIT 30
            """,
            (from_key, to_key),
        ).fetchall()
    ]
    possible_cleanup = [
        dict(row)
        for row in cur.execute(
            """
            SELECT date, merchant_clean, amount, category_id, transaction_type
            FROM transactions
            WHERE date >= ? AND date < ?
              AND (category_id = 'unknown')
            ORDER BY ABS(amount) DESC
            LIMIT 20
            """,
            (from_key, to_key),
        ).fetchall()
    ]
    budgets = get_monthly_budgets_with_actuals(year, month)
    recurring_expenses = get_recurring_expense_candidates(year, month)
    fixed_variable_breakdown = get_fixed_variable_breakdown(year, month)
    savings_objectives = get_savings_objectives()
    recurring_rules = [
        dict(row)
        for row in cur.execute(
            """
            SELECT merchant_clean, status, expected_amount, expected_day, interval_months, category_id, note
            FROM recurring_rules
            ORDER BY status = 'confirmed' DESC, merchant_clean COLLATE NOCASE
            """
        ).fetchall()
    ]
    planning_context = {
        "budgets": budgets,
        "budget_watchlist": [row for row in budgets if row.get("status") != "on_track"],
        "recurring_expenses": recurring_expenses,
        "recurring_rules": recurring_rules,
        "confirmed_recurring_expenses": [row for row in recurring_expenses if row.get("is_confirmed")],
        "fixed_variable_breakdown": fixed_variable_breakdown,
        "savings_objectives": savings_objectives,
    }
    suggested_questions = [
        "Dove sto perdendo più soldi questo mese senza accorgermene?",
        "Quale budget devo controllare per primo, senza stravolgere tutto?",
        "Quanto pesano davvero fissi e abbonamenti sulle spese variabili?",
        "Qual è il prossimo passo leggero per chiudere meglio il mese?",
    ]
    return {
        "year": year,
        "month": month,
        "user_note": note or "",
        "recap_input": recap_input,
        "planning_context": planning_context,
        "suggested_questions": suggested_questions,
        "recent_transactions": recent_transactions,
        "merchant_watchlist": merchant_watchlist,
        "category_details": category_details,
        "possible_cleanup_items": possible_cleanup,
        "previous_money_coach_runs": _latest_money_coach_runs(conn),
    }


def _build_money_coach_prompt(snapshot: Dict[str, Any]) -> str:
    context_json = json.dumps(snapshot, ensure_ascii=False, indent=2, default=str)
    return (
        "Sei Money Coach, un sub-agent Hermes separato dagli insight AI generici della dashboard.\n"
        "Parli in italiano, tono caldo, chiaro, non giudicante.\n"
        "Obiettivo: aiutare a decidere il prossimo passo pratico sui propri soldi, non produrre un recap motivazionale.\n\n"
        "Regole rigide:\n"
        "- Non dare consigli fiscali, legali o di investimento.\n"
        "- Non proporre tagli moralistici o punitivi.\n"
        "- Non dire frasi generiche tipo 'monitora le spese' senza indicare cosa guardare.\n"
        "- Usa solo evidenze presenti nel JSON. Se un dato non basta, dillo.\n"
        "- Distingui: spese necessarie, fissi/ricorrenze, spese variabili, budget caldi, obiettivi, dati da pulire.\n"
        "- Usa planning_context per budget, fissi mensilizzati, ricorrenze confermate/automatiche e obiettivi.\n"
        "- Se il mese ha pochi dati, concentrati su qualità dati e prossima importazione, non inventare pattern.\n\n"
        "Formato della risposta, massimo 350 parole:\n"
        "1) 'Cosa vedo' — 3 bullet specifici con numeri/merchant/categorie.\n"
        "2) 'Non toccherei' — 1 cosa da non colpevolizzare o tagliare.\n"
        "3) 'Da controllare' — 1-2 controlli concreti nella dashboard.\n"
        "4) 'Prossimo passo leggero' — una sola azione da fare questa settimana.\n\n"
        f"JSON dati dashboard:\n{context_json}\n"
    )


@router.post("/money-coach/run", response_model=MoneyCoachResponse)
def run_money_coach(request: MoneyCoachRequest) -> MoneyCoachResponse:
    if request.month < 1 or request.month > 12:
        raise HTTPException(status_code=400, detail="month must be between 1 and 12")
    try:
        _month_range(request.year, request.month)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    conn = get_connection()
    try:
        snapshot = _build_money_coach_snapshot(conn, request.year, request.month, request.note)
    finally:
        conn.close()

    coach_dir = OUTPUT_DIR / "money-coach"
    coach_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    snapshot_path = coach_dir / f"{stamp}_{request.year}_{request.month:02d}_context.json"
    snapshot_path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    prompt = _build_money_coach_prompt(snapshot)
    if request.dry_run:
        return MoneyCoachResponse(
            year=request.year,
            month=request.month,
            response="Dry run: snapshot creato, Money Coach Hermes non avviato.",
            snapshot_path=str(snapshot_path),
            dry_run=True,
        )

    hermes_cmd = os.getenv("MONEY_COACH_HERMES_CMD", "hermes")
    try:
        completed = subprocess.run(
            [
                hermes_cmd,
                "chat",
                "--quiet",
                "--source",
                "money-coach",
                "--toolsets",
                "safe",
                "--query",
                prompt,
            ],
            cwd=str(PROJECT_ROOT),
            text=True,
            capture_output=True,
            timeout=int(os.getenv("MONEY_COACH_TIMEOUT_SECONDS", "240")),
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(status_code=504, detail="Money Coach Hermes timed out") from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=500, detail="Hermes CLI not found") from exc

    response_text = (completed.stdout or "").strip()
    if completed.returncode != 0 or not response_text:
        error_tail = (completed.stderr or completed.stdout or "Errore sconosciuto")[-1200:]
        raise HTTPException(status_code=502, detail=f"Money Coach Hermes failed: {error_tail}")

    conn = get_connection()
    try:
        _ensure_money_coach_table(conn)
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO money_coach_runs (year, month, note, snapshot_path, response)
            VALUES (?, ?, ?, ?, ?)
            """,
            (request.year, request.month, request.note, str(snapshot_path), response_text),
        )
        conn.commit()
        run_id = int(cur.lastrowid)
    finally:
        conn.close()

    return MoneyCoachResponse(
        year=request.year,
        month=request.month,
        response=response_text,
        snapshot_path=str(snapshot_path),
        run_id=run_id,
    )

