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
