export type BehaviorBuckets = {
  essentials_spent: number;
  discretionary_spent: number;
  growth_spent: number;
};

export type BehaviorFeatures = {
  total_expenses: number;
  total_income: number;
  net: number;
  buckets: BehaviorBuckets;
  days_with_any_spend: number;
  zero_spend_days: number;
  max_spend_day_amount: number | null;
  max_spend_day_date: string | null;
  weekend_spent: number;
  weekday_spent: number;
  // Allow the backend to send extra fields without breaking the client.
  [key: string]: unknown;
};

export type BehaviorInsightsCore = {
  summary: string;
  patterns: string[];
  suggestions: string[];
};

export type BehaviorInsightsResponse = {
  year: number;
  month: number;
  features: BehaviorFeatures;
  insights: BehaviorInsightsCore;
};

export type BehaviorTrendMonth = {
  year: number;
  month: number;
  features: BehaviorFeatures;
};

export type BehaviorTrendAggregates = {
  avg_total_expenses: number;
  avg_discretionary_spent: number;
  avg_essentials_spent: number;
  avg_growth_spent: number;
  delta_current_vs_avg: {
    total_expenses: number;
    discretionary_spent: number;
    essentials_spent: number;
    growth_spent: number;
  };
};

export type BehaviorTrend = {
  window_months: number;
  months: BehaviorTrendMonth[];
  aggregates: BehaviorTrendAggregates;
};

export type BehaviorInsightsExtended = {
  year: number;
  month: number;
  features: BehaviorFeatures;
  trend: BehaviorTrend;
  insights: BehaviorInsightsCore;
};

export type MonthlyInsightBlock = {
  summary_short: string;
  patterns: string[];
  micro_actions: string[];
};

export type MonthlyRecapBlock = {
  title: string;
  summary: string;
  wins: string[];
  watchouts: string[];
  focus_next_month: string[];
  recap_markdown: string;
};

export type MonthlyChecklistBlock = {
  micro_actions_done: boolean[];
  focus_done: boolean[];
};

export type MonthlyAIOverviewResponse = {
  year: number;
  month: number;
  insight: MonthlyInsightBlock;
  recap: MonthlyRecapBlock;
  checklist: MonthlyChecklistBlock;
};

export type MoneyCoachResponse = {
  year: number;
  month: number;
  response: string;
  snapshot_path: string;
  run_id?: number | null;
  dry_run: boolean;
};

export type CategoryBudgetRow = {
  category_id: string;
  label: string;
  budget: number;
  actual: number;
  remaining: number;
  completion: number;
  status: "on_track" | "watch" | "over" | string;
};

export type RecurringExpenseCandidate = {
  merchant_clean: string;
  category_id: string;
  label: string;
  average_amount: number;
  last_amount: number;
  occurrences: number;
  last_seen: string;
  expected_day: number;
  interval_months: number;
  frequency_label: string;
  monthly_equivalent: number;
  paid_this_month: boolean;
  rule_status: "auto" | "confirmed" | "ignored" | string;
  is_confirmed: boolean;
};

export type FixedVariableBreakdown = {
  fixed_paid: number;
  fixed_expected: number;
  variable_spent: number;
  total_spent: number;
  unpaid_expected: number;
};

export type BudgetCutSuggestion = {
  category_id: string;
  label: string;
  current_budget: number;
  actual_spent: number;
  cut_amount: number;
  suggested_budget: number;
  difficulty: string;
  reason: string;
};

export type BudgetCutPlan = {
  source_year: number;
  source_month: number;
  target_year: number;
  target_month: number;
  target_total: number;
  current_budget_total: number;
  cut_needed: number;
  projected_total_after_cuts: number;
  remaining_gap?: number;
  suggestions: BudgetCutSuggestion[];
  message: string;
  applied?: boolean;
};

export type BudgetCutTargetMode = "current" | "next";

// Dashboard budget row (actual vs budget for one category, income or expense).
// Consolidated here because App.tsx and BudgetPage.tsx previously each
// declared an identical local copy (BudgetRow / BudgetPageRow).
export type BudgetRow = {
  category_id: string;
  label: string;
  actual: number;
  budget: number | null;
  difference: number | null;
  completion: number | null;
  type: "income" | "expense";
};

// Consolidated: previously duplicated as MonthlyCategorySummary (App.tsx) and
// BudgetPageCategory (BudgetPage.tsx).
export type MonthlyCategorySummary = {
  category_id: string;
  label: string;
  amount_sum: number;
};

// Consolidated: previously duplicated as CategoryMerchant (App.tsx),
// BudgetPageMerchant (BudgetPage.tsx), and TransactionsPageMerchant
// (TransactionsPage.tsx).
export type CategoryMerchant = {
  merchant_clean: string;
  amount_sum: number;
  transactions_count: number;
  merchant_raw_samples: string[];
};

export type SavingsObjective = {
  id: number;
  name: string;
  target_amount: number;
  start_date?: string | null;
  end_date?: string | null;
  account_keyword?: string | null;
  progress_amount: number;
  remaining_amount: number;
  completion: number;
};

export type AppSettings = {
  payday_day: number;
};

export async function fetchAppSettings(baseUrl: string): Promise<AppSettings> {
  const res = await fetch(`${baseUrl}/settings`);
  if (!res.ok) throw new Error(`Failed to fetch settings: ${res.status}`);
  return res.json();
}

export async function saveAppSettings(
  baseUrl: string,
  payload: Partial<AppSettings>
): Promise<AppSettings> {
  const res = await fetch(`${baseUrl}/settings`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const detail = typeof body.detail === "string" ? body.detail : null;
    throw new Error(detail || `Failed to save settings: ${res.status}`);
  }
  return res.json();
}

export async function fetchMonthlyBudgets(
  baseUrl: string,
  year: number,
  month: number
): Promise<CategoryBudgetRow[]> {
  const params = new URLSearchParams({ year: String(year), month: String(month) });
  const res = await fetch(`${baseUrl}/budgets/monthly?${params.toString()}`);
  if (!res.ok) throw new Error(`Failed to fetch monthly budgets: ${res.status}`);
  return res.json();
}

export async function saveMonthlyBudget(
  baseUrl: string,
  year: number,
  month: number,
  categoryId: string,
  amount: number
): Promise<CategoryBudgetRow> {
  const params = new URLSearchParams({ year: String(year), month: String(month) });
  const res = await fetch(`${baseUrl}/budgets/monthly?${params.toString()}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ category_id: categoryId, amount }),
  });
  if (!res.ok) throw new Error(`Failed to save monthly budget: ${res.status}`);
  return res.json();
}

export async function deleteMonthlyBudget(
  baseUrl: string,
  year: number,
  month: number,
  categoryId: string
): Promise<void> {
  const params = new URLSearchParams({ year: String(year), month: String(month) });
  const res = await fetch(
    `${baseUrl}/budgets/monthly/${encodeURIComponent(categoryId)}?${params.toString()}`,
    { method: "DELETE" }
  );
  if (!res.ok) throw new Error(`Failed to delete monthly budget: ${res.status}`);
}

export async function createBudgetCutPlan(
  baseUrl: string,
  payload: {
    source_year: number;
    source_month: number;
    target_year: number;
    target_month: number;
    target_total: number;
  }
): Promise<BudgetCutPlan> {
  const res = await fetch(`${baseUrl}/budgets/cut-plan`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(`Failed to create budget cut plan: ${res.status}`);
  return res.json();
}

export async function applyBudgetCutPlan(
  baseUrl: string,
  payload: {
    source_year: number;
    source_month: number;
    target_year: number;
    target_month: number;
    target_total: number;
  }
): Promise<BudgetCutPlan> {
  const res = await fetch(`${baseUrl}/budgets/cut-plan/apply`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(`Failed to apply budget cut plan: ${res.status}`);
  return res.json();
}

export async function fetchRecurringMonthly(
  baseUrl: string,
  year: number,
  month: number
): Promise<RecurringExpenseCandidate[]> {
  const params = new URLSearchParams({ year: String(year), month: String(month) });
  const res = await fetch(`${baseUrl}/recurring/monthly?${params.toString()}`);
  if (!res.ok) throw new Error(`Failed to fetch recurring expenses: ${res.status}`);
  return res.json();
}

export async function fetchFixedVariableBreakdown(
  baseUrl: string,
  year: number,
  month: number
): Promise<FixedVariableBreakdown> {
  const params = new URLSearchParams({ year: String(year), month: String(month) });
  const res = await fetch(`${baseUrl}/recurring/monthly/breakdown?${params.toString()}`);
  if (!res.ok) throw new Error(`Failed to fetch recurring breakdown: ${res.status}`);
  return res.json();
}

export async function saveRecurringRule(
  baseUrl: string,
  payload: {
    merchant_clean: string;
    status: "confirmed" | "ignored";
    expected_amount?: number | null;
    expected_day?: number | null;
    interval_months?: number | null;
    category_id?: string | null;
    note?: string | null;
  }
): Promise<void> {
  const res = await fetch(`${baseUrl}/recurring/rules`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(`Failed to save recurring rule: ${res.status}`);
}

export async function fetchSavingsObjectives(baseUrl: string): Promise<SavingsObjective[]> {
  const res = await fetch(`${baseUrl}/objectives`);
  if (!res.ok) throw new Error(`Failed to fetch objectives: ${res.status}`);
  return res.json();
}

export async function createSavingsObjective(
  baseUrl: string,
  payload: {
    name: string;
    target_amount: number;
    start_date?: string | null;
    end_date?: string | null;
    account_keyword?: string | null;
  }
): Promise<SavingsObjective> {
  const res = await fetch(`${baseUrl}/objectives`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(`Failed to create objective: ${res.status}`);
  return res.json();
}

export async function deleteSavingsObjective(
  baseUrl: string,
  objectiveId: number
): Promise<void> {
  const res = await fetch(`${baseUrl}/objectives/${objectiveId}`, { method: "DELETE" });
  if (!res.ok) throw new Error(`Failed to delete objective: ${res.status}`);
}

export async function addSavingsObjectiveContribution(
  baseUrl: string,
  objectiveId: number,
  amount: number
): Promise<SavingsObjective> {
  const res = await fetch(`${baseUrl}/objectives/${objectiveId}/contributions`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ amount }),
  });
  if (!res.ok) throw new Error(`Failed to add objective contribution: ${res.status}`);
  return res.json();
}

export async function fetchBehaviorInsights(
  baseUrl: string,
  year: number,
  month: number
): Promise<BehaviorInsightsResponse> {
  const params = new URLSearchParams({
    year: String(year),
    month: String(month),
  });
  const res = await fetch(`${baseUrl}/behavior/monthly/insights?${params.toString()}`);
  if (!res.ok) {
    throw new Error(`Failed to fetch behavior insights: ${res.status}`);
  }
  return res.json();
}

export async function fetchBehaviorInsightsExtended(
  baseUrl: string,
  year: number,
  month: number
): Promise<BehaviorInsightsExtended> {
  const params = new URLSearchParams({
    year: String(year),
    month: String(month),
  });
  const res = await fetch(`${baseUrl}/behavior/insights-completi?${params.toString()}`);
  if (!res.ok) {
    throw new Error(`Failed to fetch extended behavior insights: ${res.status}`);
  }
  return res.json();
}

export async function fetchMonthlyAIOverview(
  baseUrl: string,
  year: number,
  month: number,
  forceRefresh: boolean
): Promise<MonthlyAIOverviewResponse> {
  const params = new URLSearchParams({
    year: String(year),
    month: String(month),
    force_refresh: String(forceRefresh),
  });
  const res = await fetch(`${baseUrl}/behavior/monthly/ai-overview?${params.toString()}`);
  if (!res.ok) {
    throw new Error(`Failed to fetch monthly AI overview: ${res.status}`);
  }
  return res.json();
}

export async function updateMonthlyChecklist(
  baseUrl: string,
  year: number,
  month: number,
  checklist: MonthlyChecklistBlock
): Promise<MonthlyChecklistBlock> {
  const params = new URLSearchParams({
    year: String(year),
    month: String(month),
  });
  const res = await fetch(
    `${baseUrl}/behavior/monthly/ai-overview/checklist?${params.toString()}`,
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(checklist),
    }
  );
  if (!res.ok) {
    throw new Error(`Failed to update checklist: ${res.status}`);
  }
  return res.json();
}

export async function runMoneyCoach(
  baseUrl: string,
  year: number,
  month: number,
  note?: string,
  dryRun = false
): Promise<MoneyCoachResponse> {
  const res = await fetch(`${baseUrl}/money-coach/run`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      year,
      month,
      note: note || null,
      dry_run: dryRun,
    }),
  });
  if (!res.ok) {
    const payload = await res.json().catch(() => ({}));
    const detail = typeof payload.detail === "string" ? payload.detail : null;
    throw new Error(detail || `Money Coach failed: ${res.status}`);
  }
  return res.json();
}

export type TagSuggestion = {
  transaction_id: number;
  suggested_tags: string[];
  reason: string;
};

export type CategoryMonthlyPoint = {
  month: number;
  amount: number;
};

export type CategoryMonthlyTrend = {
  category_id: string;
  year: number;
  points: CategoryMonthlyPoint[];
};

export type CategoryTransaction = {
  id: number;
  date: string;
  merchant_clean: string;
  merchant_raw: string;
  amount: number;
  tags: string[];
};

export type CategoryTransactionsResponse = {
  category_id: string;
  category_label: string;
  transactions: CategoryTransaction[];
};

export type CategoryMerchantsResponse = {
  category_id: string;
  category_label: string;
  merchants: CategoryMerchant[];
};

export type MerchantReassignResponse = {
  merchant_clean: string;
  category_id: string;
  category_label: string;
  updated_transactions: number;
};

export type CategoryInfo = {
  id: string;
  label: string;
  type?: "income" | "expense" | "saving" | string;
  transactions_count?: number;
  usage_count?: number;
};

export type BulkCategoryUpdateResponse = {
  transaction_ids: number[];
  category_id: string;
  category_label: string;
  updated: number;
  updated_by_rule: number;
};

export type DailyTransaction = {
  id: number;
  date: string;
  merchant_clean: string;
  merchant_raw: string;
  amount: number;
  category_id: string;
  category_label: string;
  transaction_type: string;
  tags: string[];
};

export type DailyTransactionsResponse = {
  date: string;
  total_income: number;
  total_expenses: number;
  net: number;
  transactions: DailyTransaction[];
};

export type MonthlyTransactionsResponse = {
  year: number;
  month: number;
  total: number;
  transactions: DailyTransaction[];
};

export async function fetchTagSuggestions(
  baseUrl: string,
  txId: number
): Promise<TagSuggestion> {
  const res = await fetch(`${baseUrl}/transactions/${txId}/tag-suggestions`);
  if (!res.ok) {
    throw new Error(`Failed to fetch tag suggestions: ${res.status}`);
  }
  return res.json();
}

export async function fetchTransactionsByDate(
  baseUrl: string,
  date: string
): Promise<DailyTransactionsResponse> {
  const params = new URLSearchParams({ date });
  const res = await fetch(`${baseUrl}/transactions/by-date?${params.toString()}`);
  if (!res.ok) {
    throw new Error(`Failed to fetch transactions by date: ${res.status}`);
  }
  return res.json();
}

export async function fetchMonthlyTransactions(
  baseUrl: string,
  year: number,
  month: number
): Promise<MonthlyTransactionsResponse> {
  const params = new URLSearchParams({ year: String(year), month: String(month) });
  const res = await fetch(`${baseUrl}/transactions?${params.toString()}`);
  if (!res.ok) {
    throw new Error(`Failed to fetch monthly transactions: ${res.status}`);
  }
  return res.json();
}

export async function fetchCategories(baseUrl: string): Promise<CategoryInfo[]> {
  const res = await fetch(`${baseUrl}/categories`);
  if (!res.ok) {
    const payload = await res.json().catch(() => ({}));
    const detail = typeof payload.detail === "string" ? payload.detail : null;
    throw new Error(detail || "Impossibile caricare le categorie");
  }
  return res.json();
}

export async function createCategory(baseUrl: string, label: string): Promise<CategoryInfo> {
  const res = await fetch(`${baseUrl}/categories`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ label }),
  });
  if (!res.ok) {
    const payload = await res.json().catch(() => ({}));
    const detail = typeof payload.detail === "string" ? payload.detail : null;
    throw new Error(detail || "Impossibile creare la categoria");
  }
  return res.json();
}

export async function updateCategory(
  baseUrl: string,
  categoryId: string,
  label: string
): Promise<CategoryInfo> {
  const res = await fetch(`${baseUrl}/categories/${encodeURIComponent(categoryId)}`, {
    method: "PUT",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ label }),
  });
  if (!res.ok) {
    const payload = await res.json().catch(() => ({}));
    const detail = typeof payload.detail === "string" ? payload.detail : null;
    throw new Error(detail || "Impossibile aggiornare la categoria");
  }
  return res.json();
}

export async function deleteCategory(baseUrl: string, categoryId: string): Promise<void> {
  const res = await fetch(`${baseUrl}/categories/${encodeURIComponent(categoryId)}`, {
    method: "DELETE",
  });
  if (!res.ok) {
    const payload = await res.json().catch(() => ({}));
    const detail = typeof payload.detail === "string" ? payload.detail : null;
    throw new Error(detail || "Impossibile eliminare la categoria");
  }
}

export async function bulkUpdateTransactionCategory(
  baseUrl: string,
  transactionIds: number[],
  categoryId: string
): Promise<BulkCategoryUpdateResponse> {
  const res = await fetch(`${baseUrl}/transactions/bulk-category`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      transaction_ids: transactionIds,
      category_id: categoryId,
    }),
  });
  if (!res.ok) {
    const payload = await res.json().catch(() => ({}));
    const detail = typeof payload.detail === "string" ? payload.detail : null;
    throw new Error(detail || "Impossibile aggiornare le transazioni");
  }
  return res.json();
}

export async function fetchCategoryMonthlyTrend(
  baseUrl: string,
  categoryId: string,
  year: number
): Promise<CategoryMonthlyTrend> {
  const params = new URLSearchParams({
    year: String(year),
  });
  const res = await fetch(
    `${baseUrl}/categories/${categoryId}/monthly-trend?${params.toString()}`
  );
  if (!res.ok) {
    throw new Error(`Failed to fetch category monthly trend: ${res.status}`);
  }
  return res.json();
}

export async function fetchCategoryTransactions(
  baseUrl: string,
  year: number,
  month: number,
  categoryId: string
): Promise<CategoryTransactionsResponse> {
  const params = new URLSearchParams({
    year: String(year),
    month: String(month),
    category_id: categoryId,
  });
  const res = await fetch(`${baseUrl}/summary/monthly/category-transactions?${params.toString()}`);
  if (!res.ok) {
    throw new Error(`Failed to fetch category transactions: ${res.status}`);
  }
  return res.json();
}

export async function fetchCategoryMerchants(
  baseUrl: string,
  year: number,
  month: number,
  categoryId: string
): Promise<CategoryMerchantsResponse> {
  const params = new URLSearchParams({
    year: String(year),
    month: String(month),
    category_id: categoryId,
  });
  const res = await fetch(`${baseUrl}/summary/monthly/category-merchants?${params.toString()}`);
  if (!res.ok) {
    const payload = await res.json().catch(() => ({ detail: "Errore" }));
    throw new Error(payload.detail || "Impossibile caricare i merchant della categoria");
  }
  return res.json();
}

export async function reassignMerchantCategory(
  baseUrl: string,
  merchantClean: string,
  categoryId: string
): Promise<MerchantReassignResponse> {
  const res = await fetch(`${baseUrl}/merchants/reassign`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ merchant_clean: merchantClean, category_id: categoryId }),
  });
  if (!res.ok) {
    const payload = await res.json().catch(() => ({ detail: "Errore" }));
    throw new Error(payload.detail || "Impossibile riassegnare il merchant");
  }
  return res.json();
}
