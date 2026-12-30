"""Transaction listing/filtering, tags, bulk category updates, merchant reassignment, and deletion."""
from __future__ import annotations

from datetime import date
from typing import List

from fastapi import APIRouter, HTTPException, Query

from db import (
    delete_transaction,
    get_category_label,
    get_connection,
    kind_sql,
    register_movement_kind,
    set_merchant_category_override,
    update_transactions_category,
)
from ..api_shared import (
    _month_range,
    _normalize_category_id,
    _parse_date,
)
from ..schemas import (
    BulkCategoryUpdateRequest,
    BulkCategoryUpdateResponse,
    DailyTransactionSummary,
    DailyTransactionsResponse,
    MerchantReassignRequest,
    MerchantReassignResponse,
    MonthlyTransactionsResponse,
)

router = APIRouter()

# The API keeps the name "expense" for what movement_kind calls "spend".
TYPE_SQL = f"COALESCE(REPLACE({kind_sql('t')}, 'spend', 'expense'), 'transfer')"


@router.get("/transactions", response_model=MonthlyTransactionsResponse)
def list_monthly_transactions(year: int, month: int) -> MonthlyTransactionsResponse:
    try:
        start_date, end_date = _month_range(year, month)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    conn = get_connection()
    transactions: List[DailyTransactionSummary] = []
    try:
        register_movement_kind(conn)
        cur = conn.cursor()
        cur.execute(
            f"""
            SELECT
                t.id,
                t.date,
                t.merchant_clean,
                t.merchant_raw,
                t.amount,
                t.category_id,
                COALESCE(c.label, t.category_id) AS category_label,
                {TYPE_SQL} AS transaction_type
            FROM transactions AS t
            LEFT JOIN categories AS c ON c.id = t.category_id
            WHERE t.date IS NOT NULL
            ORDER BY t.date ASC, t.id ASC
            """
        )
        filtered_rows = []
        transaction_ids: List[int] = []
        for row in cur.fetchall():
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
                DailyTransactionSummary(
                    id=tx_id,
                    date=row[1],
                    merchant_clean=row[2] or "",
                    merchant_raw=row[3] or "",
                    amount=float(row[4] or 0.0),
                    category_id=row[5] or "unknown",
                    category_label=row[6] or row[5] or "Senza categoria",
                    transaction_type=row[7] or "",
                    tags=tags_map.get(tx_id, []),
                )
            )
    finally:
        conn.close()

    return MonthlyTransactionsResponse(
        year=year,
        month=month,
        total=len(transactions),
        transactions=transactions,
    )


@router.get("/transactions/by-date", response_model=DailyTransactionsResponse)
def get_transactions_by_date(date_value: date = Query(..., alias="date")) -> DailyTransactionsResponse:
    conn = get_connection()
    transactions: List[DailyTransactionSummary] = []
    try:
        register_movement_kind(conn)
        cur = conn.cursor()
        cur.execute(
            f"""
            SELECT
                t.id,
                t.date,
                t.merchant_clean,
                t.merchant_raw,
                t.amount,
                t.category_id,
                COALESCE(c.label, t.category_id) AS category_label,
                {TYPE_SQL} AS transaction_type
            FROM transactions AS t
            LEFT JOIN categories AS c ON c.id = t.category_id
            WHERE substr(t.date, 1, 10) = ?
            ORDER BY t.date ASC, t.id ASC
            """,
            (date_value.isoformat(),),
        )
        rows = cur.fetchall()
        transaction_ids = [int(row[0]) for row in rows]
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

        total_income = 0.0
        total_expenses = 0.0
        for row in rows:
            tx_id = int(row[0])
            amount = float(row[4] or 0.0)
            transaction_type = row[7] or ""
            if transaction_type == "income":
                total_income += amount
            elif transaction_type == "expense":
                total_expenses += amount
            transactions.append(
                DailyTransactionSummary(
                    id=tx_id,
                    date=row[1],
                    merchant_clean=row[2] or "",
                    merchant_raw=row[3] or "",
                    amount=amount,
                    category_id=row[5] or "unknown",
                    category_label=row[6] or row[5] or "Senza categoria",
                    transaction_type=transaction_type,
                    tags=tags_map.get(tx_id, []),
                )
            )
    finally:
        conn.close()

    return DailyTransactionsResponse(
        date=date_value,
        total_income=total_income,
        total_expenses=total_expenses,
        net=total_income + total_expenses,
        transactions=transactions,
    )


@router.post("/transactions/bulk-category", response_model=BulkCategoryUpdateResponse)
def bulk_update_transaction_category(request: BulkCategoryUpdateRequest) -> BulkCategoryUpdateResponse:
    if not request.transaction_ids:
        raise HTTPException(status_code=400, detail="transaction_ids is required")
    normalized_category = _normalize_category_id(request.category_id)
    try:
        result = update_transactions_category(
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
        updated=result["updated_by_ids"],
        updated_by_rule=result["updated_by_rule"],
    )


@router.post("/merchants/reassign", response_model=MerchantReassignResponse)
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


@router.delete("/transactions/{transaction_id}")
def delete_transaction_route(transaction_id: int) -> dict[str, object]:
    if transaction_id <= 0:
        raise HTTPException(status_code=400, detail="Invalid transaction_id")
    deleted = delete_transaction(transaction_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Transaction not found")
    return {"transaction_id": transaction_id, "deleted": True}
