import { useCallback, useEffect, useRef, useState } from "react";
import {
  fetchFixedVariableBreakdown,
  fetchRecurringMonthly,
  saveRecurringRule,
} from "../api";
import type { FixedVariableBreakdown, RecurringExpenseCandidate } from "../api";

export function useRecurringRules(apiBaseUrl: string, year: number, month: number) {
  const [recurringExpenses, setRecurringExpenses] = useState<RecurringExpenseCandidate[]>([]);
  const [fixedVariableBreakdown, setFixedVariableBreakdown] = useState<FixedVariableBreakdown | null>(null);
  const [error, setError] = useState<string | null>(null);
  const latestRequestRef = useRef(0);

  // Lo stato si aggiorna solo nei callback della promise (mai in modo sincrono),
  // così l'effetto di caricamento non provoca render a cascata.
  const refreshRecurring = useCallback(() => {
    const requestId = ++latestRequestRef.current;
    return Promise.all([
      fetchRecurringMonthly(apiBaseUrl, year, month),
      fetchFixedVariableBreakdown(apiBaseUrl, year, month),
    ]).then(
      ([recurring, breakdown]) => {
        if (requestId === latestRequestRef.current) {
          setRecurringExpenses(recurring);
          setFixedVariableBreakdown(breakdown);
          setError(null);
        }
        return { recurring, breakdown };
      },
      (err: unknown) => {
        if (requestId === latestRequestRef.current) {
          setError((err as Error).message || "Impossibile caricare le spese ricorrenti");
        }
        throw err;
      }
    );
  }, [apiBaseUrl, year, month]);

  useEffect(() => {
    void refreshRecurring().catch(() => undefined);
  }, [refreshRecurring]);

  const handleSaveRecurringRule = useCallback(
    async (payload: {
      merchant_clean: string;
      status: "confirmed" | "ignored";
      expected_amount?: number | null;
      expected_day?: number | null;
      interval_months?: number | null;
      category_id?: string | null;
      note?: string | null;
    }) => {
      await saveRecurringRule(apiBaseUrl, payload);
      await refreshRecurring();
    },
    [apiBaseUrl, refreshRecurring]
  );

  return {
    recurringExpenses,
    fixedVariableBreakdown,
    error,
    refreshRecurring,
    handleSaveRecurringRule,
  };
}
