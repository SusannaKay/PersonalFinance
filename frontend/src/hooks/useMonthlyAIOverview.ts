import { useCallback, useEffect, useState } from "react";
import { fetchMonthlyAIOverview } from "../api";
import type { MonthlyAIOverviewResponse } from "../api";

export function useMonthlyAIOverview(apiBaseUrl: string, year: number, month: number) {
  const [overview, setOverview] = useState<MonthlyAIOverviewResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadOverview = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await fetchMonthlyAIOverview(apiBaseUrl, year, month);
      setOverview(response);
    } catch (err) {
      const message =
        err instanceof Error && err.message
          ? err.message
          : "Errore nel caricamento degli insight AI";
      setError(message);
      setOverview(null);
    } finally {
      setLoading(false);
    }
  }, [apiBaseUrl, year, month]);

  useEffect(() => {
    setOverview(null);
    setError(null);
    setLoading(false);
  }, [apiBaseUrl, year, month]);

  return { overview, loading, error, loadOverview };
}

