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
  [key: string]: any;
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

export type SyncStatus = {
  last_sync_ts: string | null;
  last_sync_status: string | null;
  last_sync_message: string | null;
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

export async function fetchSyncStatus(baseUrl: string): Promise<SyncStatus> {
  const res = await fetch(`${baseUrl}/sync/status`);
  if (!res.ok) {
    throw new Error(`Failed to fetch sync status: ${res.status}`);
  }
  return res.json();
}

export async function runSync(baseUrl: string): Promise<{ status: string }> {
  const res = await fetch(`${baseUrl}/sync/run`, { method: "POST" });
  if (!res.ok) {
    throw new Error(`Failed to start sync: ${res.status}`);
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
