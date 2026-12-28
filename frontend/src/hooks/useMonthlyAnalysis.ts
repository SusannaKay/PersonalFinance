import { useEffect, useState } from "react";
import { fetchMonthlyAnalysis } from "../api";
import type { MonthlyAnalysisResponse } from "../api";

type State = { key: string; data: MonthlyAnalysisResponse | null; error: string | null };

export function useMonthlyAnalysis(apiBaseUrl: string, year: number, month: number) {
  const key = `${year}-${month}`;
  const [state, setState] = useState<State>({ key: "", data: null, error: null });

  useEffect(() => {
    let cancelled = false;
    fetchMonthlyAnalysis(apiBaseUrl, year, month).then(
      (data) => {
        if (!cancelled) setState({ key, data, error: null });
      },
      (err: unknown) => {
        if (!cancelled) setState({ key, data: null, error: (err as Error).message });
      }
    );
    return () => {
      cancelled = true;
    };
  }, [apiBaseUrl, year, month, key]);

  const loading = state.key !== key;
  return { data: loading ? null : state.data, error: loading ? null : state.error, loading };
}
