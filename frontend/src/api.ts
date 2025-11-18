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
