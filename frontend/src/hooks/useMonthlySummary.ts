import { useCallback, useEffect, useMemo, useState } from "react";
import { fetchAppSettings, fetchTransactionsByDate, saveAppSettings } from "../api";
import type { AppSettings, DailyTransactionsResponse } from "../api";

type MonthlyCategorySummary = { category_id: string; label: string; amount_sum: number };
type TopMerchant = { merchant_clean: string; total_spent: number; transactions_count: number };
type DailyExpense = { date: string; amount: number };
type DailyNet = { date: string; amount: number };
type ExcludedMovements = {
  transfers_count: number;
  transfers_total: number;
  transfers: { date: string; merchant: string; amount: number }[];
  saved_total: number;
};

export type MonthlySummary = {
  year: number;
  month: number;
  total_income: number;
  total_expenses: number;
  net: number;
  by_category: MonthlyCategorySummary[];
  top_merchants: TopMerchant[];
  spending_days?: number;
  zero_spend_days?: number;
  estimated_zero_spend_saving?: number;
  daily_expenses?: DailyExpense[];
  daily_net?: DailyNet[];
  excluded?: ExcludedMovements;
};

/**
 * Monthly summary, available years, app settings and the transactions of a
 * single day. The selected month lives in App.tsx, which also refreshes the
 * other domains (budgets, recurring costs, objectives).
 */
export function useMonthlySummary(apiBaseUrl: string, year: number, month: number) {
  const [availableYears, setAvailableYears] = useState<number[]>([]);
  const [summaryError, setSummaryError] = useState<string | null>(null);
  const [summaryData, setSummaryData] = useState<MonthlySummary | null>(null);
  const [appSettings, setAppSettings] = useState<AppSettings>({ payday_day: 1, account_holder: "" });
  const [settingsError, setSettingsError] = useState<string | null>(null);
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

  const refreshSummaryOnly = useCallback(async () => {
    const summary = await fetchMonthlySummary();
    setSummaryData(summary);
    return summary;
  }, [fetchMonthlySummary]);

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

  const handleSaveSettings = useCallback(
    async (changes: Partial<AppSettings>) => {
      const payload = await saveAppSettings(apiBaseUrl, changes);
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
    dailyTransactions,
    dailyTransactionsLoading,
    dailyTransactionsError,
    refreshSummaryOnly,
    handleSaveSettings,
    handleCalendarDateSelect,
    closeDailyTransactions,
  };
}
