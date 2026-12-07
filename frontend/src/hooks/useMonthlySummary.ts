import { useCallback, useEffect, useMemo, useState } from "react";
import { fetchAppSettings, fetchTransactionsByDate, saveAppSettings } from "../api";
import type { AppSettings, DailyTransactionsResponse } from "../api";

type MonthlyCategorySummary = { category_id: string; label: string; amount_sum: number };
type TagSummary = { tag: string; amount_sum: number };
type TopMerchant = { merchant_clean: string; total_spent: number; transactions_count: number };
type DailyExpense = { date: string; amount: number };
type DailyNet = { date: string; amount: number };

export type MonthlySummary = {
  year: number;
  month: number;
  total_income: number;
  total_expenses: number;
  net: number;
  by_category: MonthlyCategorySummary[];
  by_tag: TagSummary[];
  top_merchants: TopMerchant[];
  spending_days?: number;
  zero_spend_days?: number;
  estimated_zero_spend_saving?: number;
  daily_expenses?: DailyExpense[];
  daily_net?: DailyNet[];
};

type ZeroSpendGoal = {
  year: number;
  month: number;
  zero_spend_days_target: number | null;
};

/**
 * Owns the monthly summary, available years, app settings (payday), the
 * zero-spend goal, and the daily-transactions drill-down modal. Does NOT
 * own year/month themselves (App.tsx does, since every other domain hook
 * needs them as a constructor parameter) and does NOT orchestrate the
 * cross-domain refresh (budgets/recurring/savings objectives) — that stays
 * in App.tsx, which is the natural place for coordinating multiple hooks.
 */
export function useMonthlySummary(apiBaseUrl: string, year: number, month: number) {
  const [availableYears, setAvailableYears] = useState<number[]>([]);
  const [summaryError, setSummaryError] = useState<string | null>(null);
  const [summaryData, setSummaryData] = useState<MonthlySummary | null>(null);
  const [appSettings, setAppSettings] = useState<AppSettings>({ payday_day: 1 });
  const [settingsError, setSettingsError] = useState<string | null>(null);
  const [zeroSpendTarget, setZeroSpendTarget] = useState<number | null>(null);
  const [dailyTransactions, setDailyTransactions] = useState<DailyTransactionsResponse | null>(null);
  const [dailyTransactionsLoading, setDailyTransactionsLoading] = useState(false);
  const [dailyTransactionsError, setDailyTransactionsError] = useState<string | null>(null);

  const fetchMonthlySummary = useCallback(async (): Promise<MonthlySummary> => {
    const response = await fetch(`${apiBaseUrl}/summary/monthly?year=${year}&month=${month}`);
    if (!response.ok) {
      const payload = await response.json().catch(() => ({ detail: "Errore" }));
      throw new Error(payload.detail || "Impossibile caricare il riepilogo");
    }
    return (await response.json()) as MonthlySummary;
  }, [apiBaseUrl, year, month]);

  const refreshAvailableYears = useCallback(async () => {
    const response = await fetch(`${apiBaseUrl}/summary/years`);
    if (!response.ok) {
      const payload = await response.json().catch(() => ({ detail: "Errore" }));
      throw new Error(payload.detail || "Impossibile caricare gli anni disponibili");
    }
    const payload = (await response.json()) as { years: number[] };
    setAvailableYears(payload.years ?? []);
    return payload.years ?? [];
  }, [apiBaseUrl]);

  const fetchZeroSpendGoal = useCallback(async (): Promise<number | null> => {
    const response = await fetch(
      `${apiBaseUrl}/behavior/goals/zero-spend?year=${year}&month=${month}`
    );
    if (!response.ok) {
      return null;
    }
    const payload = (await response.json()) as ZeroSpendGoal;
    const value = payload?.zero_spend_days_target;
    return typeof value === "number" ? value : null;
  }, [apiBaseUrl, year, month]);

  const refreshSummaryOnly = useCallback(async () => {
    const [summary, goal] = await Promise.all([
      fetchMonthlySummary(),
      fetchZeroSpendGoal().catch(() => null),
    ]);
    setSummaryData(summary);
    setZeroSpendTarget(goal);
    return summary;
  }, [fetchMonthlySummary, fetchZeroSpendGoal]);

  const refreshAppSettings = useCallback(async () => {
    try {
      const payload = await fetchAppSettings(apiBaseUrl);
      setAppSettings(payload);
      setSettingsError(null);
      return payload;
    } catch (err) {
      const message = (err as Error).message || "Impossibile caricare le impostazioni";
      setSettingsError(message);
      throw err;
    }
  }, [apiBaseUrl]);

  const handleSavePaydayDay = useCallback(
    async (day: number) => {
      const payload = await saveAppSettings(apiBaseUrl, { payday_day: day });
      setAppSettings(payload);
      setSettingsError(null);
    },
    [apiBaseUrl]
  );

  useEffect(() => {
    void refreshAvailableYears().catch((err) => setSummaryError((err as Error).message));
  }, [refreshAvailableYears]);

  useEffect(() => {
    void refreshAppSettings().catch(() => undefined);
  }, [refreshAppSettings]);

  const dailyNet = useMemo(() => summaryData?.daily_net ?? [], [summaryData]);

  const handleCalendarDateSelect = useCallback(
    async (date: string) => {
      setDailyTransactionsLoading(true);
      setDailyTransactionsError(null);
      setDailyTransactions({
        date,
        total_income: 0,
        total_expenses: 0,
        net: dailyNet.find((item) => item.date.slice(0, 10) === date)?.amount ?? 0,
        transactions: [],
      });
      try {
        setDailyTransactions(await fetchTransactionsByDate(apiBaseUrl, date));
      } catch (err) {
        setDailyTransactionsError(
          (err as Error).message || "Impossibile caricare le transazioni del giorno."
        );
      } finally {
        setDailyTransactionsLoading(false);
      }
    },
    [apiBaseUrl, dailyNet]
  );

  const closeDailyTransactions = useCallback(() => {
    setDailyTransactions(null);
    setDailyTransactionsError(null);
    setDailyTransactionsLoading(false);
  }, []);

  return {
    availableYears,
    summaryError,
    setSummaryError,
    summaryData,
    setSummaryData,
    appSettings,
    settingsError,
    zeroSpendTarget,
    setZeroSpendTarget,
    dailyTransactions,
    dailyTransactionsLoading,
    dailyTransactionsError,
    fetchMonthlySummary,
    refreshAvailableYears,
    fetchZeroSpendGoal,
    refreshSummaryOnly,
    refreshAppSettings,
    handleSavePaydayDay,
    handleCalendarDateSelect,
    closeDailyTransactions,
  };
}
