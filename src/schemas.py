"""Pydantic request and response models of the API."""
from __future__ import annotations

from datetime import date
from typing import List, Optional

from pydantic import BaseModel


class AppSettingsResponse(BaseModel):
    payday_day: int = 1
    account_holder: str = ""


class AppSettingsMutation(BaseModel):
    payday_day: Optional[int] = None
    account_holder: Optional[str] = None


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


class CategoryBudgetRow(BaseModel):
    category_id: str
    label: str
    budget: float
    actual: float
    remaining: float
    completion: float
    status: str


class CategoryBudgetMutation(BaseModel):
    category_id: str
    amount: float


class BudgetCutPlanRequest(BaseModel):
    source_year: int
    source_month: int
    target_year: int
    target_month: int
    target_total: float


class RecurringExpenseCandidate(BaseModel):
    merchant_clean: str
    category_id: str
    label: str
    average_amount: float
    last_amount: float
    occurrences: int
    last_seen: str
    expected_day: int
    interval_months: int = 1
    frequency_label: str = "mensile"
    monthly_equivalent: float = 0.0
    paid_this_month: bool
    rule_status: str = "auto"
    is_confirmed: bool = False


class RecurringRuleMutation(BaseModel):
    merchant_clean: str
    status: str = "confirmed"
    expected_amount: Optional[float] = None
    expected_day: Optional[int] = None
    interval_months: Optional[int] = 1
    category_id: Optional[str] = None
    note: Optional[str] = None


class FixedVariableBreakdown(BaseModel):
    fixed_paid: float
    fixed_expected: float
    variable_spent: float
    total_spent: float
    unpaid_expected: float


class SavingsObjectiveResponse(BaseModel):
    id: int
    name: str
    target_amount: float
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    account_keyword: Optional[str] = None
    progress_amount: float
    remaining_amount: float
    completion: float


class SavingsObjectiveMutation(BaseModel):
    name: str
    target_amount: float
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    account_keyword: Optional[str] = None


class ObjectiveContributionMutation(BaseModel):
    amount: float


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


class DailyNet(BaseModel):
    date: date
    amount: float


class ExcludedTransfer(BaseModel):
    date: str
    merchant: str
    amount: float


class ExcludedMovements(BaseModel):
    transfers_count: int = 0
    transfers_total: float = 0.0
    transfers: List[ExcludedTransfer] = []
    saved_total: float = 0.0


class MonthlySummary(BaseModel):
    year: int
    month: int
    total_income: float
    total_expenses: float
    net: float
    by_category: List[MonthlyCategorySummary]
    top_merchants: List[TopMerchant]
    spending_days: Optional[int] = None
    zero_spend_days: Optional[int] = None
    estimated_zero_spend_saving: Optional[float] = None
    daily_expenses: List[DailyExpense] = []
    daily_net: List[DailyNet] = []
    excluded: ExcludedMovements = ExcludedMovements()


class AvailableYearsResponse(BaseModel):
    years: List[int]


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
    updated_by_rule: int = 0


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


class DailyTransactionSummary(TransactionSummary):
    category_id: str
    category_label: str
    transaction_type: str


class CategoryTransactionsResponse(BaseModel):
    category_id: str
    category_label: str
    transactions: List[TransactionSummary]


class DailyTransactionsResponse(BaseModel):
    date: date
    total_income: float
    total_expenses: float
    net: float
    transactions: List[DailyTransactionSummary]


class MonthlyTransactionsResponse(BaseModel):
    year: int
    month: int
    total: int
    transactions: List[DailyTransactionSummary]


class MerchantReassignRequest(BaseModel):
    merchant_clean: str
    category_id: str


class MerchantReassignResponse(BaseModel):
    merchant_clean: str
    category_id: str
    category_label: str
    updated_transactions: int
