"""FastAPI wrapper exposing the bank-cleaner pipeline."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd
from datetime import date, datetime
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from analytics import compute_behavior_features, compute_behavior_trend
from db import (
    CATEGORIES,
    add_tag_to_transaction,
    delete_transaction,
    get_category_monthly_trend,
    get_category_label,
    get_connection,
    get_transaction_by_id,
    remove_tag_from_transaction,
    save_transactions_from_df,
    set_merchant_category_override,
)

from .ai_behavior_insights import (
    generate_behavior_insights,
    generate_behavior_insights_with_trend,
)
from .amount_utils import normalize_amount_series
from .ai_tag_suggester import suggest_tags_for_transaction
from .category_assigner import assign_category_smart
from .ingestion import load_and_normalize
from .merchant_cleaner import clean_merchant, is_readable
from .report import generate_report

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


class MonthlySummary(BaseModel):
    year: int
    month: int
    total_income: float
    total_expenses: float
    net: float
    by_category: List[MonthlyCategorySummary]
    by_tag: List[TagSummary]
    top_merchants: List[TopMerchant]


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
        start_date, end_date = _month_range(year, month)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    conn = get_connection()
    top_merchants: List[TopMerchant] = []
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT date, amount FROM transactions WHERE date IS NOT NULL"
        )
        total_income = 0.0
        total_expenses = 0.0
        for row in cur.fetchall():
            parsed_date = _parse_date(row[0])
            if parsed_date and start_date <= parsed_date < end_date:
                amount = float(row[1] or 0.0)
                if amount > 0:
                    total_income += amount
                else:
                    total_expenses += amount

        cur.execute(
            """
            SELECT t.date, t.amount, t.category_id, c.label
            FROM transactions AS t
            JOIN categories AS c ON c.id = t.category_id
            WHERE t.date IS NOT NULL
            """
        )
        category_totals: dict[str, float] = {}
        category_labels: dict[str, str] = {}
        for row in cur.fetchall():
            parsed_date = _parse_date(row[0])
            if parsed_date and start_date <= parsed_date < end_date:
                category_id = row[2]
                category_totals[category_id] = category_totals.get(category_id, 0.0) + float(row[1] or 0.0)
                category_labels[category_id] = row[3]
        by_category = [
            MonthlyCategorySummary(
                category_id=cat_id,
                label=category_labels.get(cat_id, cat_id),
                amount_sum=amount,
            )
            for cat_id, amount in sorted(
                category_totals.items(), key=lambda item: abs(item[1]), reverse=True
            )
        ]

        cur.execute(
            """
            SELECT t.date, t.amount, tg.name
            FROM transactions AS t
            JOIN transaction_tags AS tt ON t.id = tt.transaction_id
            JOIN tags AS tg ON tg.id = tt.tag_id
            WHERE t.date IS NOT NULL
            """
        )
        tag_totals: dict[str, float] = {}
        for row in cur.fetchall():
            parsed_date = _parse_date(row[0])
            if parsed_date and start_date <= parsed_date < end_date:
                tag = row[2]
                tag_totals[tag] = tag_totals.get(tag, 0.0) + float(row[1] or 0.0)
        net = total_income + total_expenses
        by_tag = [
            TagSummary(tag=tag, amount_sum=amount)
            for tag, amount in sorted(tag_totals.items(), key=lambda item: abs(item[1]), reverse=True)
        ]

        cur.execute(
            """
            SELECT date, merchant_clean, amount
            FROM transactions
            WHERE amount < 0 AND date IS NOT NULL
            """
        )
        merchant_totals: dict[str, tuple[float, int]] = {}
        for row in cur.fetchall():
            parsed_date = _parse_date(row[0])
            if not parsed_date or not (start_date <= parsed_date < end_date):
                continue
            merchant = row[1] or ""
            amount = float(row[2] or 0.0)
            total, count = merchant_totals.get(merchant, (0.0, 0))
            merchant_totals[merchant] = (total + amount, count + 1)
        top_merchants = [
            TopMerchant(
                merchant_clean=merchant,
                total_spent=totals[0],
                transactions_count=totals[1],
            )
            for merchant, totals in sorted(
                merchant_totals.items(), key=lambda item: abs(item[1][0]), reverse=True
            )[:5]
        ]
    finally:
        conn.close()

    return MonthlySummary(
        year=year,
        month=month,
        total_income=float(total_income),
        total_expenses=float(total_expenses),
        net=float(net),
        by_category=by_category,
        by_tag=by_tag,
        top_merchants=top_merchants,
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


@app.get("/categories", response_model=List[CategoryInfo])
def list_categories() -> List[CategoryInfo]:
    return [
        CategoryInfo(id=cat_id, label=label)
        for cat_id, label in sorted(CATEGORIES.items(), key=lambda item: item[1])
    ]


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
