import { useCallback, useEffect, useRef, useState } from "react";
import {
  addSavingsObjectiveContribution,
  createSavingsObjective,
  deleteSavingsObjective,
  fetchSavingsObjectives,
} from "../api";
import type { SavingsObjective } from "../api";

export function useSavingsObjectives(apiBaseUrl: string) {
  const [savingsObjectives, setSavingsObjectives] = useState<SavingsObjective[]>([]);
  const [error, setError] = useState<string | null>(null);
  const latestRequestRef = useRef(0);

  // Lo stato si aggiorna solo nei callback della promise (mai in modo sincrono),
  // così l'effetto di caricamento non provoca render a cascata.
  const refreshSavingsObjectives = useCallback(() => {
    const requestId = ++latestRequestRef.current;
    return fetchSavingsObjectives(apiBaseUrl).then(
      (objectives) => {
        if (requestId === latestRequestRef.current) {
          setSavingsObjectives(objectives);
          setError(null);
        }
        return objectives;
      },
      (err: unknown) => {
        if (requestId === latestRequestRef.current) {
          setError((err as Error).message || "Impossibile caricare gli obiettivi");
        }
        throw err;
      }
    );
  }, [apiBaseUrl]);

  useEffect(() => {
    void refreshSavingsObjectives().catch(() => undefined);
  }, [refreshSavingsObjectives]);

  const handleCreateObjective = useCallback(
    async (payload: {
      name: string;
      target_amount: number;
      start_date?: string | null;
      end_date?: string | null;
      account_keyword?: string | null;
    }) => {
      await createSavingsObjective(apiBaseUrl, payload);
      await refreshSavingsObjectives();
    },
    [apiBaseUrl, refreshSavingsObjectives]
  );

  const handleDeleteObjective = useCallback(
    async (objectiveId: number) => {
      await deleteSavingsObjective(apiBaseUrl, objectiveId);
      await refreshSavingsObjectives();
    },
    [apiBaseUrl, refreshSavingsObjectives]
  );

  const handleAddObjectiveContribution = useCallback(
    async (objectiveId: number, amount: number) => {
      await addSavingsObjectiveContribution(apiBaseUrl, objectiveId, amount);
      await refreshSavingsObjectives();
    },
    [apiBaseUrl, refreshSavingsObjectives]
  );

  return {
    savingsObjectives,
    error,
    refreshSavingsObjectives,
    handleCreateObjective,
    handleDeleteObjective,
    handleAddObjectiveContribution,
  };
}
