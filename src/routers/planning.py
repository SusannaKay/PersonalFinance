"""Category budgets, budget-cut suggestions, recurring rules, savings objectives, and the zero-spend behavior goal."""
from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, HTTPException

from db import (
    add_objective_contribution,
    apply_budget_cut_suggestions,
    delete_category_budget,
    delete_recurring_rule,
    delete_savings_objective,
    get_behavior_goal,
    get_connection,
    get_fixed_variable_breakdown,
    get_monthly_budgets_with_actuals,
    get_recurring_expense_candidates,
    get_savings_objectives,
    suggest_budget_cuts,
    upsert_category_budget,
    upsert_recurring_rule,
    upsert_savings_objective,
)
from ..api_shared import _month_range
from ..schemas import (
    BudgetCutPlanRequest,
    CategoryBudgetMutation,
    CategoryBudgetRow,
    FixedVariableBreakdown,
    ObjectiveContributionMutation,
    RecurringExpenseCandidate,
    RecurringRuleMutation,
    SavingsObjectiveMutation,
    SavingsObjectiveResponse,
    ZeroSpendGoal,
)

router = APIRouter()


@router.get("/budgets/monthly", response_model=List[CategoryBudgetRow])
def get_monthly_budgets(year: int, month: int) -> List[CategoryBudgetRow]:
    if month < 1 or month > 12:
        raise HTTPException(status_code=400, detail="month must be between 1 and 12")
    try:
        rows = get_monthly_budgets_with_actuals(year, month)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return [CategoryBudgetRow(**row) for row in rows]


@router.put("/budgets/monthly", response_model=CategoryBudgetRow)
def put_monthly_budget(year: int, month: int, payload: CategoryBudgetMutation) -> CategoryBudgetRow:
    if month < 1 or month > 12:
        raise HTTPException(status_code=400, detail="month must be between 1 and 12")
    try:
        upsert_category_budget(year, month, payload.category_id, payload.amount)
        rows = get_monthly_budgets_with_actuals(year, month)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    for row in rows:
        if row["category_id"] == payload.category_id:
            return CategoryBudgetRow(**row)
    raise HTTPException(status_code=404, detail="Budget not found")


@router.delete("/budgets/monthly/{category_id}")
def remove_monthly_budget(year: int, month: int, category_id: str) -> dict[str, bool]:
    deleted = delete_category_budget(year, month, category_id)
    return {"deleted": deleted}


@router.post("/budgets/cut-plan")
def create_budget_cut_plan(payload: BudgetCutPlanRequest) -> Dict[str, Any]:
    try:
        return suggest_budget_cuts(
            source_year=payload.source_year,
            source_month=payload.source_month,
            target_year=payload.target_year,
            target_month=payload.target_month,
            target_total=payload.target_total,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/budgets/cut-plan/apply")
def apply_budget_cut_plan(payload: BudgetCutPlanRequest) -> Dict[str, Any]:
    try:
        return apply_budget_cut_suggestions(
            source_year=payload.source_year,
            source_month=payload.source_month,
            target_year=payload.target_year,
            target_month=payload.target_month,
            target_total=payload.target_total,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/recurring/monthly", response_model=List[RecurringExpenseCandidate])
def get_monthly_recurring_candidates(year: int, month: int) -> List[RecurringExpenseCandidate]:
    if month < 1 or month > 12:
        raise HTTPException(status_code=400, detail="month must be between 1 and 12")
    try:
        rows = get_recurring_expense_candidates(year, month)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return [RecurringExpenseCandidate(**row) for row in rows]


@router.get("/recurring/monthly/breakdown", response_model=FixedVariableBreakdown)
def get_recurring_breakdown(year: int, month: int) -> FixedVariableBreakdown:
    try:
        return FixedVariableBreakdown(**get_fixed_variable_breakdown(year, month))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/recurring/rules", response_model=RecurringRuleMutation)
def put_recurring_rule(payload: RecurringRuleMutation) -> RecurringRuleMutation:
    try:
        row = upsert_recurring_rule(
            merchant_clean=payload.merchant_clean,
            status=payload.status,
            expected_amount=payload.expected_amount,
            expected_day=payload.expected_day,
            interval_months=payload.interval_months,
            category_id=payload.category_id,
            note=payload.note,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return RecurringRuleMutation(**row)


@router.delete("/recurring/rules/{merchant_clean}")
def remove_recurring_rule(merchant_clean: str) -> dict[str, bool]:
    return {"deleted": delete_recurring_rule(merchant_clean)}


@router.get("/objectives", response_model=List[SavingsObjectiveResponse])
def list_savings_objectives() -> List[SavingsObjectiveResponse]:
    return [SavingsObjectiveResponse(**row) for row in get_savings_objectives()]


@router.post("/objectives", response_model=SavingsObjectiveResponse)
def create_savings_objective(payload: SavingsObjectiveMutation) -> SavingsObjectiveResponse:
    try:
        created = upsert_savings_objective(
            name=payload.name,
            target_amount=payload.target_amount,
            start_date=payload.start_date,
            end_date=payload.end_date,
            account_keyword=payload.account_keyword,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    for row in get_savings_objectives():
        if row["id"] == created["id"]:
            return SavingsObjectiveResponse(**row)
    raise HTTPException(status_code=404, detail="Objective not found")


@router.post("/objectives/{objective_id}/contributions", response_model=SavingsObjectiveResponse)
def create_objective_contribution(
    objective_id: int, payload: ObjectiveContributionMutation
) -> SavingsObjectiveResponse:
    try:
        add_objective_contribution(objective_id, payload.amount)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    for row in get_savings_objectives():
        if row["id"] == objective_id:
            return SavingsObjectiveResponse(**row)
    raise HTTPException(status_code=404, detail="Objective not found")


@router.delete("/objectives/{objective_id}")
def remove_savings_objective(objective_id: int) -> dict[str, bool]:
    return {"deleted": delete_savings_objective(objective_id)}


@router.get("/behavior/goals/zero-spend", response_model=ZeroSpendGoal)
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
