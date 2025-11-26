import { useCallback, useEffect, useState } from "react";
import { fetchMonthlyAIOverview, updateMonthlyChecklist } from "../api";
import type { MonthlyAIOverviewResponse, MonthlyChecklistBlock } from "../api";

export function useMonthlyAIOverview(apiBaseUrl: string, year: number, month: number) {
  const [data, setData] = useState<MonthlyAIOverviewResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadFromServer = useCallback(
    async (forceRefresh: boolean) => {
      setLoading(true);
      setError(null);
      try {
        const response = await fetchMonthlyAIOverview(apiBaseUrl, year, month, forceRefresh);
        setData(response);
      } catch (err) {
        const message =
          err instanceof Error && err.message
            ? err.message
            : "Errore nel caricamento degli insight AI";
        setError(message);
        setData(null);
      } finally {
        setLoading(false);
      }
    },
    [apiBaseUrl, year, month]
  );

  const updateChecklist = useCallback(
    async (checklist: MonthlyChecklistBlock) => {
      try {
        const saved = await updateMonthlyChecklist(apiBaseUrl, year, month, checklist);
        setData((prev) => (prev ? { ...prev, checklist: saved } : prev));
      } catch (err) {
        console.error("Failed to update checklist", err);
      }
    },
    [apiBaseUrl, year, month]
  );

  useEffect(() => {
    setData(null);
    setError(null);
    setLoading(false);
  }, [apiBaseUrl, year, month]);

  return { data, loading, error, loadFromServer, updateChecklist };
}
