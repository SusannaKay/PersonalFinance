"""FastAPI wrapper exposing the bank-cleaner pipeline."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd
from datetime import date, datetime
from fastapi import BackgroundTasks, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from dotenv import load_dotenv

load_dotenv()

from analytics import (
    build_monthly_recap_input,
    compute_behavior_features,
    compute_behavior_trend,
    compute_monthly_summary,
)
from db import (
    CATEGORIES,
    add_tag_to_transaction,
    create_category,
    delete_category as delete_category_entry,
    delete_transaction,
    get_category_monthly_trend,
    get_category_label,
    get_connection,
    get_monthly_ai_overview as db_get_monthly_ai_overview,
    get_transaction_by_id,
    init_db,
    reload_categories_from_db,
    remove_tag_from_transaction,
    save_transactions_from_df,
    set_merchant_category_override,
    update_category_label,
    update_transactions_category,
    upsert_monthly_ai_overview,
    upsert_behavior_goal,
    get_behavior_goal,
)
from .brain_sync import loadSyncState, runSync

from .ai_behavior_insights import (
    generate_behavior_insights,
    generate_behavior_insights_with_trend,
)
from .ai_monthly_recap import generate_monthly_recap
from .ai_monthly_overview import generate_monthly_overview
from .amount_utils import normalize_amount_series
from .ai_tag_suggester import suggest_tags_for_transaction
from .category_assigner import assign_category_smart
from .ingestion import load_and_normalize
from .merchant_cleaner import clean_merchant, is_readable
from .report import generate_report

init_db()
reload_categories_from_db()

app = FastAPI(title="bank-cleaner API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:3000",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
OUTPUT_DIR = Path("output")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/output", StaticFiles(directory=str(OUTPUT_DIR)), name="output")


@app.get("/health")
def health_check() -> dict[str, str]:
    """Simple endpoint for uptime monitoring."""
    return {"status": "ok"}


class CategoryBreakdown(BaseModel):
    category: str
    count: int
    amount_sum: float


class CleanedRowSample(BaseModel):
    date: Optional[str] = None
    merchant_raw: Optional[str] = None
    merchant_clean: Optional[str] = None
    amount: Optional[float] = None
    category: Optional[str] = None
    source_file: Optional[str] = None


class CleanResponse(BaseModel):
    total_transactions: int
    readable_merchants: int
    readable_ratio: float
    category_summary: List[CategoryBreakdown]
    sample: List[CleanedRowSample]
    report_url: Optional[str] = None
    csv_url: Optional[str] = None
    inserted: Optional[int] = None
    skipped: Optional[int] = None


class MonthlyCategorySummary(BaseModel):
    category_id: str
    label: str
    amount_sum: float


class TagSummary(BaseModel):
    tag: str
    amount_sum: float


class BehaviorInsights(BaseModel):
    year: int
    month: int
    features: Dict[str, Any]
    insights: Dict[str, Any]


class BehaviorInsightsExtended(BaseModel):
    year: int
    month: int
    features: Dict[str, Any]
    trend: Dict[str, Any]
    insights: Dict[str, Any]


class ZeroSpendGoal(BaseModel):
    year: int
    month: int
    zero_spend_days_target: Optional[int] = None


class MonthlyInsightBlock(BaseModel):
    summary_short: str
    patterns: List[str]
    micro_actions: List[str]
    zero_spend_days_target_next_month: Optional[int] = None


class MonthlyRecapBlock(BaseModel):
    title: str
    summary: str
    wins: List[str]
    watchouts: List[str]
    focus_next_month: List[str]
    recap_markdown: str


class MonthlyChecklistBlock(BaseModel):
    micro_actions_done: List[bool]
    focus_done: List[bool]


class MonthlyAIOverviewResponse(BaseModel):
    year: int
    month: int
    insight: MonthlyInsightBlock
    recap: MonthlyRecapBlock
    checklist: MonthlyChecklistBlock


class MonthlyChecklistUpdate(BaseModel):
    micro_actions_done: List[bool]
    focus_done: List[bool]


class MonthlyRecapResponse(BaseModel):
    year: int
    month: int
    recap_input: Dict[str, Any]
    recap: Dict[str, Any]


class TagInfo(BaseModel):
    name: str
    usage_count: int


class TopMerchant(BaseModel):
    merchant_clean: str
    total_spent: float
    transactions_count: int


class CategoryMerchant(BaseModel):
    merchant_clean: str
    amount_sum: float
    transactions_count: int
    merchant_raw_samples: List[str]


class DailyExpense(BaseModel):
    date: date
    amount: float


class MonthlySummary(BaseModel):
    year: int
    month: int
    total_income: float
    total_expenses: float
    net: float
    by_category: List[MonthlyCategorySummary]
    by_tag: List[TagSummary]
    top_merchants: List[TopMerchant]
    spending_days: Optional[int] = None
    zero_spend_days: Optional[int] = None
    estimated_zero_spend_saving: Optional[float] = None
    daily_expenses: List[DailyExpense] = []


class CategoryMonthlyPoint(BaseModel):
    month: int
    amount: float


class CategoryMonthlyTrend(BaseModel):
    category_id: str
    year: int
    points: List[CategoryMonthlyPoint]


class CategoryInfo(BaseModel):
    id: str
    label: str


class SyncStatusResponse(BaseModel):
    last_sync_ts: Optional[str] = None
    last_sync_status: Optional[str] = None
    last_sync_message: Optional[str] = None


class SyncRunResponse(BaseModel):
    status: str


class CategoryMutationRequest(BaseModel):
    label: str


class BulkCategoryUpdateRequest(BaseModel):
    transaction_ids: List[int]
    category_id: str


class BulkCategoryUpdateResponse(BaseModel):
    transaction_ids: List[int]
    category_id: str
    category_label: str
    updated: int


class CategoryMerchantsResponse(BaseModel):
    category_id: str
    category_label: str
    merchants: List[CategoryMerchant]


class TransactionSummary(BaseModel):
    id: int
    date: str
    merchant_clean: str
    merchant_raw: str
    amount: float
    tags: List[str] = []


class CategoryTransactionsResponse(BaseModel):
    category_id: str
    category_label: str
    transactions: List[TransactionSummary]


class MerchantReassignRequest(BaseModel):
    merchant_clean: str
    category_id: str


class MerchantReassignResponse(BaseModel):
    merchant_clean: str
    category_id: str
    category_label: str
    updated_transactions: int


class TagMutationRequest(BaseModel):
    tag: str


class TransactionTagsResponse(BaseModel):
    transaction_id: int
    tags: List[str]


class TagSuggestion(BaseModel):
    transaction_id: int
    suggested_tags: List[str]
    reason: str


@app.get("/sync/status", response_model=SyncStatusResponse)
def get_sync_status() -> SyncStatusResponse:
    state = loadSyncState()
    return SyncStatusResponse(**state)


@app.post("/sync/run", response_model=SyncRunResponse)
def run_sync(background_tasks: BackgroundTasks) -> SyncRunResponse:
    background_tasks.add_task(runSync)
    return SyncRunResponse(status="started")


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
    if normalized not in CATEGORIES:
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


@app.get("/summary/monthly", response_model=MonthlySummary)
def get_monthly_summary(year: int, month: int) -> MonthlySummary:
    if month < 1 or month > 12:
        raise HTTPException(status_code=400, detail="month must be between 1 and 12")

    try:
        _month_range(year, month)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    conn = get_connection()
    try:
        summary_data = compute_monthly_summary(conn, year, month)
    finally:
        conn.close()

    return MonthlySummary(
        year=summary_data.get("year", year),
        month=summary_data.get("month", month),
        total_income=float(summary_data.get("total_income", 0.0)),
        total_expenses=float(summary_data.get("total_expenses", 0.0)),
        net=float(summary_data.get("net", 0.0)),
        by_category=[
            MonthlyCategorySummary(**item)
            for item in summary_data.get("by_category", [])
        ],
        by_tag=[TagSummary(**item) for item in summary_data.get("by_tag", [])],
        top_merchants=[
            TopMerchant(**item)
            for item in summary_data.get("top_merchants", [])
        ],
        spending_days=summary_data.get("spending_days"),
        zero_spend_days=summary_data.get("zero_spend_days"),
        estimated_zero_spend_saving=summary_data.get("estimated_zero_spend_saving"),
        daily_expenses=[
            DailyExpense(**item)
            for item in summary_data.get("daily_expenses", [])
        ],
    )


@app.get("/behavior/monthly")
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


@app.get("/behavior/monthly/insights", response_model=BehaviorInsights)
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

    insights = generate_behavior_insights(features)
    return BehaviorInsights(
        year=year,
        month=month,
        features=features,
        insights=insights,
    )


@app.get("/behavior/insights-completi", response_model=BehaviorInsightsExtended)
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

    insights = generate_behavior_insights_with_trend(features, trend)
    return BehaviorInsightsExtended(
        year=year,
        month=month,
        features=features,
        trend=trend,
        insights=insights,
    )


@app.get("/behavior/monthly/ai-overview", response_model=MonthlyAIOverviewResponse)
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


@app.get("/behavior/goals/zero-spend", response_model=ZeroSpendGoal)
def get_zero_spend_goal(year: int, month: int) -> ZeroSpendGoal:
    if month < 1 or month > 12:
        raise HTTPException(status_code=400, detail="month must be between 1 and 12")
    try:
        _month_range(year, month)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    conn = get_connection()
    try:
        target = get_behavior_goal(conn, year, month, "zero_spend_days")
        return ZeroSpendGoal(
            year=year,
            month=month,
            zero_spend_days_target=target,
        )
    finally:
        conn.close()


@app.patch("/behavior/monthly/ai-overview/checklist", response_model=MonthlyChecklistBlock)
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


@app.get("/behavior/monthly/recap", response_model=MonthlyRecapResponse)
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


@app.get("/categories", response_model=List[CategoryInfo])
def list_categories() -> List[CategoryInfo]:
    return [
        CategoryInfo(id=cat_id, label=label)
        for cat_id, label in sorted(CATEGORIES.items(), key=lambda item: item[1])
    ]


@app.post("/categories", response_model=CategoryInfo)
def create_category_api(request: CategoryMutationRequest) -> CategoryInfo:
    try:
        created = create_category(request.label)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    reload_categories_from_db()
    return CategoryInfo(id=created["id"], label=created["label"])


@app.put("/categories/{category_id}", response_model=CategoryInfo)
def update_category_api(category_id: str, request: CategoryMutationRequest) -> CategoryInfo:
    try:
        updated = update_category_label(category_id, request.label)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    reload_categories_from_db()
    return CategoryInfo(id=updated["id"], label=updated["label"])


@app.delete("/categories/{category_id}")
def delete_category_api(category_id: str) -> dict[str, object]:
    try:
        delete_category_entry(category_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    reload_categories_from_db()
    return {"category_id": category_id, "deleted": True}


@app.get("/tags", response_model=List[TagInfo])
def list_tags() -> List[TagInfo]:
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT tg.name, COUNT(tt.transaction_id) as usage_count
            FROM tags AS tg
            LEFT JOIN transaction_tags AS tt ON tt.tag_id = tg.id
            WHERE tg.archived = 0
            GROUP BY tg.id, tg.name
            ORDER BY tg.name COLLATE NOCASE
            """
        )
        return [
            TagInfo(name=row[0], usage_count=int(row[1] or 0))
            for row in cur.fetchall()
        ]
    finally:
        conn.close()


@app.get("/summary/monthly/category-merchants", response_model=CategoryMerchantsResponse)
def get_category_merchants(year: int, month: int, category_id: str) -> CategoryMerchantsResponse:
    normalized_category = _normalize_category_id(category_id)
    try:
        start_date, end_date = _month_range(year, month)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT date, merchant_clean, merchant_raw, amount
            FROM transactions
            WHERE category_id = ? AND date IS NOT NULL
            """,
            (normalized_category,),
        )
        merchant_totals: dict[str, dict[str, object]] = {}
        for row in cur.fetchall():
            parsed_date = _parse_date(row[0])
            if not parsed_date or not (start_date <= parsed_date < end_date):
                continue
            merchant = row[1] or ""
            merchant_raw = row[2] or ""
            amount = float(row[3] or 0.0)
            stats = merchant_totals.setdefault(
                merchant,
                {"amount": 0.0, "count": 0, "raws": set()},
            )
            stats["amount"] = float(stats["amount"]) + amount
            stats["count"] = int(stats["count"]) + 1
            if merchant_raw:
                stats["raws"].add(merchant_raw)
    finally:
        conn.close()

    merchants = []
    for merchant, stats in sorted(
        merchant_totals.items(), key=lambda item: abs(item[1]["amount"]), reverse=True
    ):
        raw_examples = sorted(stats["raws"])[:5]
        merchants.append(
            CategoryMerchant(
                merchant_clean=merchant,
                amount_sum=float(stats["amount"]),
                transactions_count=int(stats["count"]),
                merchant_raw_samples=raw_examples,
            )
        )

    return CategoryMerchantsResponse(
        category_id=normalized_category,
        category_label=get_category_label(normalized_category),
        merchants=merchants,
    )


@app.get(
    "/summary/monthly/category-transactions",
    response_model=CategoryTransactionsResponse,
)
def get_category_transactions(year: int, month: int, category_id: str) -> CategoryTransactionsResponse:
    normalized_category = _normalize_category_id(category_id)
    try:
        start_date, end_date = _month_range(year, month)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    conn = get_connection()
    transactions: List[TransactionSummary] = []
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT id, date, merchant_clean, merchant_raw, amount
            FROM transactions
            WHERE category_id = ? AND date IS NOT NULL
            """,
            (normalized_category,),
        )
        rows = cur.fetchall()
        filtered_rows = []
        transaction_ids: List[int] = []
        for row in rows:
            parsed_date = _parse_date(row[1])
            if not parsed_date or not (start_date <= parsed_date < end_date):
                continue
            filtered_rows.append(row)
            transaction_ids.append(int(row[0]))

        tags_map: dict[int, List[str]] = {}
        if transaction_ids:
            placeholders = ",".join("?" for _ in transaction_ids)
            cur.execute(
                f"""
                SELECT tt.transaction_id, tg.name
                FROM transaction_tags AS tt
                JOIN tags AS tg ON tg.id = tt.tag_id
                WHERE tt.transaction_id IN ({placeholders})
                ORDER BY tg.name COLLATE NOCASE
                """,
                transaction_ids,
            )
            for tag_row in cur.fetchall():
                tx_id = int(tag_row[0])
                tags_map.setdefault(tx_id, []).append(tag_row[1])

        for row in filtered_rows:
            tx_id = int(row[0])
            transactions.append(
                TransactionSummary(
                    id=tx_id,
                    date=row[1],
                    merchant_clean=row[2] or "",
                    merchant_raw=row[3] or "",
                    amount=float(row[4] or 0.0),
                    tags=tags_map.get(tx_id, []),
                )
            )
    finally:
        conn.close()

    transactions.sort(key=lambda item: item.date)
    return CategoryTransactionsResponse(
        category_id=normalized_category,
        category_label=get_category_label(normalized_category),
        transactions=transactions,
    )


@app.get(
    "/categories/{category_id}/monthly-trend",
    response_model=CategoryMonthlyTrend,
)
def get_category_monthly_trend_api(category_id: str, year: int) -> CategoryMonthlyTrend:
    """
    Return the monthly expense totals for the requested category and year.
    """

    normalized_category = (category_id or "").strip()
    if not normalized_category:
        raise HTTPException(status_code=400, detail="category_id is required")

    conn = get_connection()
    try:
        trend = get_category_monthly_trend(conn, normalized_category, year)
    finally:
        conn.close()

    return CategoryMonthlyTrend(
        category_id=trend["category_id"],
        year=trend["year"],
        points=[
            CategoryMonthlyPoint(
                month=int(point["month"]),
                amount=float(point["amount"]),
            )
            for point in trend["points"]
        ],
    )


@app.get("/transactions/{tx_id}/tag-suggestions", response_model=TagSuggestion)
def get_tag_suggestions_for_transaction(tx_id: int) -> TagSuggestion:
    conn = get_connection()
    try:
        transaction = get_transaction_by_id(conn, tx_id)
    finally:
        conn.close()

    if not transaction:
        raise HTTPException(status_code=404, detail="Transaction not found")

    transaction_payload = {
        "id": transaction.get("id"),
        "date": transaction.get("date"),
        "merchant_clean": transaction.get("merchant_clean"),
        "merchant_raw": transaction.get("merchant_raw"),
        "amount": transaction.get("amount"),
        "category_id": transaction.get("category_id"),
    }

    result = suggest_tags_for_transaction(transaction_payload)
    suggested_tags = result.get("tags") if isinstance(result, dict) else []
    if not isinstance(suggested_tags, list):
        suggested_tags = []
    reason = result.get("reason") if isinstance(result, dict) else ""
    reason_text = str(reason).strip() if reason else "Motivazione non fornita"

    return TagSuggestion(
        transaction_id=tx_id,
        suggested_tags=[str(tag) for tag in suggested_tags if isinstance(tag, str)],
        reason=reason_text,
    )


@app.post(
    "/transactions/{transaction_id}/tags",
    response_model=TransactionTagsResponse,
)
def add_transaction_tag(transaction_id: int, request: TagMutationRequest) -> TransactionTagsResponse:
    tag = _normalize_tag(request.tag)
    try:
        add_tag_to_transaction(transaction_id, tag)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return TransactionTagsResponse(transaction_id=transaction_id, tags=_get_transaction_tags(transaction_id))


@app.delete(
    "/transactions/{transaction_id}/tags",
    response_model=TransactionTagsResponse,
)
def remove_transaction_tag(transaction_id: int, tag: str = Query(..., description="Tag da rimuovere")) -> TransactionTagsResponse:
    normalized_tag = _normalize_tag(tag)
    remove_tag_from_transaction(transaction_id, normalized_tag)
    return TransactionTagsResponse(transaction_id=transaction_id, tags=_get_transaction_tags(transaction_id))


@app.post("/transactions/bulk-category", response_model=BulkCategoryUpdateResponse)
def bulk_update_transaction_category(request: BulkCategoryUpdateRequest) -> BulkCategoryUpdateResponse:
    if not request.transaction_ids:
        raise HTTPException(status_code=400, detail="transaction_ids is required")
    normalized_category = _normalize_category_id(request.category_id)
    try:
        updated = update_transactions_category(
            request.transaction_ids,
            normalized_category,
            persist_rule=True,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return BulkCategoryUpdateResponse(
        transaction_ids=request.transaction_ids,
        category_id=normalized_category,
        category_label=get_category_label(normalized_category),
        updated=updated,
    )

@app.post("/clean", response_model=CleanResponse)
async def clean_statements(files: List[UploadFile] = File(...)) -> CleanResponse:
    if not files:
        raise HTTPException(status_code=400, detail="No files uploaded")

    temp_dir = Path(tempfile.mkdtemp(prefix="bank_cleaner_api_"))
    csv_paths: List[str] = []
    try:
        for upload in files:
            filename = upload.filename or f"upload_{len(csv_paths) + 1}.csv"
            destination = temp_dir / filename
            with destination.open("wb") as fh:
                while chunk := await upload.read(8192):
                    fh.write(chunk)
            await upload.close()
            csv_paths.append(str(destination))

        df = load_and_normalize(csv_paths)
        if df.empty:
            raise HTTPException(status_code=400, detail="No transactions found")

        if "merchant_clean" not in df.columns:
            df["merchant_clean"] = df["merchant_raw"].apply(clean_merchant)
        else:
            df["merchant_clean"] = df["merchant_clean"].fillna("").astype(str)

        conn = get_connection()
        try:
            df["category_id"] = df.apply(
                lambda row: assign_category_smart(
                    conn,
                    merchant_clean=row.get("merchant_clean"),
                    merchant_raw=row.get("merchant_raw"),
                    amount=row.get("amount"),
                    description=row.get("description"),
                ),
                axis=1,
            )
        finally:
            conn.close()

        df["category"] = df["category_id"].apply(
            lambda cat_id: CATEGORIES.get(cat_id, CATEGORIES["unknown"])
        )

        total_transactions = len(df)
        readable_merchants = int(df["merchant_clean"].apply(is_readable).sum())
        readable_ratio = readable_merchants / total_transactions if total_transactions else 0.0

        amounts = normalize_amount_series(df.get("amount", pd.Series(dtype=float)))
        df["amount_numeric"] = amounts.fillna(0.0)
        category_summary_df = (
            df.groupby("category")["amount_numeric"].agg(count="size", amount_sum="sum").reset_index()
        )
        category_summary = [
            CategoryBreakdown(
                category=str(row["category"]),
                count=int(row["count"]),
                amount_sum=float(row["amount_sum"]),
            )
            for _, row in category_summary_df.iterrows()
        ]

        sample_columns = [
            col
            for col in ["date", "merchant_raw", "merchant_clean", "amount", "category", "source_file"]
            if col in df.columns
        ]
        sample_rows = df[sample_columns].head(20) if sample_columns else pd.DataFrame()
        sample: List[CleanedRowSample] = []
        if not sample_rows.empty:
            coerced_sample_amounts = (
                normalize_amount_series(sample_rows["amount"])
                if "amount" in sample_rows.columns
                else None
            )
            for idx, row in sample_rows.iterrows():
                amount_value = None
                if coerced_sample_amounts is not None:
                    amount_raw = coerced_sample_amounts.iloc[idx]
                    if pd.notna(amount_raw):
                        amount_value = float(round(amount_raw, 2))

                sample.append(
                    CleanedRowSample(
                        date=_safe_value(row.get("date")),
                        merchant_raw=_safe_value(row.get("merchant_raw")),
                        merchant_clean=_safe_value(row.get("merchant_clean")),
                        amount=amount_value,
                        category=_safe_value(row.get("category")),
                        source_file=_safe_value(row.get("source_file")),
                    )
                )

        output_df = df.drop(columns=["amount_numeric"], errors="ignore")
        csv_url: Optional[str] = None
        report_url: Optional[str] = None
        try:
            merged_csv_path = OUTPUT_DIR / "merged_clean.csv"
            output_df.to_csv(merged_csv_path, index=False)
            csv_url = f"/output/{merged_csv_path.name}"
        except Exception as exc:
            print(f"Warning: CSV export failed: {exc}")

        try:
            report_path = OUTPUT_DIR / "report.html"
            generate_report(output_df, str(report_path))
            report_url = f"/output/{report_path.name}"
        except Exception as exc:
            print(f"Warning: Report generation failed: {exc}")

        inserted = skipped = 0
        try:
            inserted, skipped = save_transactions_from_df(output_df)
        except Exception as exc:
            # Log to console, but don't block the API response
            print(f"Warning: DB persistence failed: {exc}")

        response = CleanResponse(
            total_transactions=total_transactions,
            readable_merchants=readable_merchants,
            readable_ratio=readable_ratio,
            category_summary=category_summary,
            sample=sample,
            report_url=report_url,
            csv_url=csv_url,
            inserted=inserted,
            skipped=skipped,
        )
        return response
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


@app.post("/merchants/reassign", response_model=MerchantReassignResponse)
def reassign_merchant_category(request: MerchantReassignRequest) -> MerchantReassignResponse:
    merchant_clean = (request.merchant_clean or "").strip()
    if not merchant_clean:
        raise HTTPException(status_code=400, detail="merchant_clean is required")
    category_id = _normalize_category_id(request.category_id)
    try:
        updated = set_merchant_category_override(merchant_clean, category_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return MerchantReassignResponse(
        merchant_clean=merchant_clean,
        category_id=category_id,
        category_label=get_category_label(category_id),
        updated_transactions=updated,
    )


@app.delete("/transactions/{transaction_id}")
def delete_transaction_route(transaction_id: int) -> dict[str, object]:
    if transaction_id <= 0:
        raise HTTPException(status_code=400, detail="Invalid transaction_id")
    deleted = delete_transaction(transaction_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Transaction not found")
    return {"transaction_id": transaction_id, "deleted": True}
