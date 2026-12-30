"""Monthly summary, available years, per-category merchant/transaction breakdowns, and category trend endpoints."""
from __future__ import annotations

from typing import List

from fastapi import APIRouter, HTTPException

from analytics import compute_monthly_summary
from db import (
    get_category_label,
    get_category_monthly_trend,
    get_connection,
    kind_sql,
    register_movement_kind,
)
from ..api_shared import _month_range, _normalize_category_id, _parse_date
from ..schemas import (
    AvailableYearsResponse,
    CategoryMerchant,
    CategoryMerchantsResponse,
    CategoryMonthlyPoint,
    CategoryMonthlyTrend,
    CategoryTransactionsResponse,
    DailyExpense,
    DailyNet,
    MonthlyCategorySummary,
    MonthlySummary,
    TopMerchant,
    TransactionSummary,
)

router = APIRouter()


@router.get("/summary/monthly", response_model=MonthlySummary)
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
        daily_net=[
            DailyNet(**item)
            for item in summary_data.get("daily_net", [])
        ],
        excluded=summary_data["excluded"],
    )


@router.get("/summary/years", response_model=AvailableYearsResponse)
def get_summary_years() -> AvailableYearsResponse:
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT DISTINCT CAST(substr(date, 1, 4) AS INTEGER) AS year
            FROM transactions
            WHERE date IS NOT NULL
              AND substr(date, 1, 4) GLOB '[0-9][0-9][0-9][0-9]'
            ORDER BY year DESC
            """
        )
        years = [int(row[0]) for row in cur.fetchall() if row[0]]
    finally:
        conn.close()
    return AvailableYearsResponse(years=years)


@router.get("/summary/monthly/category-merchants", response_model=CategoryMerchantsResponse)
def get_category_merchants(year: int, month: int, category_id: str) -> CategoryMerchantsResponse:
    normalized_category = _normalize_category_id(category_id)
    try:
        start_date, end_date = _month_range(year, month)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    conn = get_connection()
    try:
        register_movement_kind(conn)
        cur = conn.cursor()
        cur.execute(
            f"""
            SELECT date, merchant_clean, merchant_raw, amount
            FROM transactions
            WHERE category_id = ? AND date IS NOT NULL AND {kind_sql()} IN ('spend', 'income', 'refund')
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


@router.get(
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
        register_movement_kind(conn)
        cur = conn.cursor()
        cur.execute(
            f"""
            SELECT id, date, merchant_clean, merchant_raw, amount
            FROM transactions
            WHERE category_id = ? AND date IS NOT NULL AND {kind_sql()} IN ('spend', 'income', 'refund')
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



@router.get(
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
