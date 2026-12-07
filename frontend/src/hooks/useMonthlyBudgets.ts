import { useCallback, useEffect, useRef, useState } from "react";
import {
  applyBudgetCutPlan,
  createBudgetCutPlan,
  deleteMonthlyBudget,
  fetchMonthlyBudgets,
  saveMonthlyBudget,
} from "../api";
import type { BudgetCutPlan, BudgetCutTargetMode, CategoryBudgetRow } from "../api";

const getPreviousMonth = (year: number, month: number) => ({
  year: month === 1 ? year - 1 : year,
  month: month === 1 ? 12 : month - 1,
});

const getNextMonth = (year: number, month: number) => ({
  year: month === 12 ? year + 1 : year,
  month: month === 12 ? 1 : month + 1,
});

export function useMonthlyBudgets(apiBaseUrl: string, year: number, month: number) {
  const [monthlyBudgets, setMonthlyBudgets] = useState<CategoryBudgetRow[]>([]);
  const [error, setError] = useState<string | null>(null);
  const latestRequestRef = useRef(0);

  // Lo stato si aggiorna solo nei callback della promise (mai in modo sincrono),
  // così l'effetto di caricamento non provoca render a cascata.
  const refreshMonthlyBudgets = useCallback(() => {
    const requestId = ++latestRequestRef.current;
    return fetchMonthlyBudgets(apiBaseUrl, year, month).then(
      (budgets) => {
        if (requestId === latestRequestRef.current) {
          setMonthlyBudgets(budgets);
          setError(null);
        }
        return budgets;
      },
      (err: unknown) => {
        if (requestId === latestRequestRef.current) {
          setError((err as Error).message || "Impossibile caricare i budget");
        }
        throw err;
      }
    );
  }, [apiBaseUrl, year, month]);

  useEffect(() => {
    void refreshMonthlyBudgets().catch(() => undefined);
  }, [refreshMonthlyBudgets]);

  const handleSetCategoryBudget = useCallback(
    (categoryId: string, budget: number | null) => {
      if (budget === null) {
        void deleteMonthlyBudget(apiBaseUrl, year, month, categoryId)
          .then(() => refreshMonthlyBudgets())
          .catch((err) => setError((err as Error).message));
      } else {
        void saveMonthlyBudget(apiBaseUrl, year, month, categoryId, budget)
          .then(() => refreshMonthlyBudgets())
          .catch((err) => setError((err as Error).message));
      }
    },
    [apiBaseUrl, year, month, refreshMonthlyBudgets]
  );

  const handleCreateBudgetCutPlan = useCallback(
    async (targetTotal: number, targetMode: BudgetCutTargetMode): Promise<BudgetCutPlan> => {
      const source = getPreviousMonth(year, month);
      const target = targetMode === "current" ? { year, month } : getNextMonth(year, month);
      return createBudgetCutPlan(apiBaseUrl, {
        source_year: source.year,
        source_month: source.month,
        target_year: target.year,
        target_month: target.month,
        target_total: targetTotal,
      });
    },
    [apiBaseUrl, year, month]
  );

  const handleApplyBudgetCutPlan = useCallback(
    async (targetTotal: number, targetMode: BudgetCutTargetMode): Promise<BudgetCutPlan> => {
      const source = getPreviousMonth(year, month);
      const target = targetMode === "current" ? { year, month } : getNextMonth(year, month);
      const plan = await applyBudgetCutPlan(apiBaseUrl, {
        source_year: source.year,
        source_month: source.month,
        target_year: target.year,
        target_month: target.month,
        target_total: targetTotal,
      });
      if (target.year === year && target.month === month) {
        await refreshMonthlyBudgets();
      }
      return plan;
    },
    [apiBaseUrl, year, month, refreshMonthlyBudgets]
  );

  return {
    monthlyBudgets,
    error,
    refreshMonthlyBudgets,
    handleSetCategoryBudget,
    handleCreateBudgetCutPlan,
    handleApplyBudgetCutPlan,
  };
}
