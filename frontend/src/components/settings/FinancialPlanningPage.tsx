import React, { useCallback, useMemo, useRef, useState } from "react";
import type {
  BudgetCutPlan,
  BudgetCutTargetMode,
  CategoryBudgetRow,
  CategoryInfo,
  FixedVariableBreakdown,
  RecurringExpenseCandidate,
  SavingsObjective,
} from "../../api";
import { formatCurrency, formatPercentage } from "../../utils/formatting";
import { UndoToast } from "../common/UndoToast";
import { useUndoableDelete } from "../../hooks/useUndoableDelete";
import { SkeletonList } from "../common/Skeleton";

const TYPE_OPTIONS = [
  { value: "expense", label: "Spese" },
  { value: "income", label: "Entrate" },
  { value: "saving", label: "Risparmio" },
];

const getTypeLabel = (type?: string) => {
  const match = TYPE_OPTIONS.find((option) => option.value === type);
  return match ? match.label : type ?? "—";
};

const getBudgetStatusLabel = (status?: string) => {
  if (status === "over") return "Sforato";
  if (status === "watch") return "Da guardare";
  if (status === "on_track") return "Ok";
  return "—";
};

type PlanningTab = "plan" | "recurring" | "objectives" | "cuts";
type ObjectiveDurationUnit = "weeks" | "months" | "years";

type ObjectiveDraft = {
  name: string;
  target_amount: string;
  start_date: string;
  duration_value: string;
  duration_unit: ObjectiveDurationUnit;
};

const addObjectiveDuration = (
  startDate: string,
  value: number,
  unit: ObjectiveDurationUnit
) => {
  if (!startDate || !Number.isFinite(value) || value <= 0) return null;
  const date = new Date(`${startDate}T00:00:00`);
  if (Number.isNaN(date.getTime())) return null;
  if (unit === "weeks") date.setDate(date.getDate() + value * 7);
  if (unit === "months") date.setMonth(date.getMonth() + value);
  if (unit === "years") date.setFullYear(date.getFullYear() + value);
  return date.toISOString().slice(0, 10);
};

type FinancialPlanningPageProps = {
  categories: CategoryInfo[];
  loading: boolean;
  error: string | null;
  year: number;
  month: number;
  monthlyBudgets: CategoryBudgetRow[];
  recurringExpenses: RecurringExpenseCandidate[];
  fixedVariableBreakdown: FixedVariableBreakdown | null;
  savingsObjectives: SavingsObjective[];
  onSetCategoryBudget: (categoryId: string, budget: number | null) => void;
  onCreateObjective: (payload: {
    name: string;
    target_amount: number;
    start_date?: string | null;
    end_date?: string | null;
    account_keyword?: string | null;
  }) => Promise<void>;
  onDeleteObjective: (objectiveId: number) => Promise<void>;
  onAddObjectiveContribution: (objectiveId: number, amount: number) => Promise<void>;
  onSaveRecurringRule: (payload: {
    merchant_clean: string;
    status: "confirmed" | "ignored";
    expected_amount?: number | null;
    expected_day?: number | null;
    interval_months?: number | null;
    category_id?: string | null;
    note?: string | null;
  }) => Promise<void>;
  onCreateBudgetCutPlan: (targetTotal: number, targetMode: BudgetCutTargetMode) => Promise<BudgetCutPlan>;
  onApplyBudgetCutPlan: (targetTotal: number, targetMode: BudgetCutTargetMode) => Promise<BudgetCutPlan>;
};

export const FinancialPlanningPage: React.FC<FinancialPlanningPageProps> = ({
  categories,
  loading,
  error,
  year,
  month,
  monthlyBudgets,
  recurringExpenses,
  fixedVariableBreakdown,
  savingsObjectives,
  onSetCategoryBudget,
  onCreateObjective,
  onDeleteObjective,
  onAddObjectiveContribution,
  onSaveRecurringRule,
  onCreateBudgetCutPlan,
  onApplyBudgetCutPlan,
}) => {
  const objectiveStartDateRef = useRef<HTMLInputElement | null>(null);
  const [activeTab, setActiveTab] = useState<PlanningTab>("plan");
  const [showAllCategories, setShowAllCategories] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);
  const [budgetDrafts, setBudgetDrafts] = useState<Record<string, string>>({});
  const [objectiveDraft, setObjectiveDraft] = useState<ObjectiveDraft>({
    name: "",
    target_amount: "",
    start_date: "",
    duration_value: "1",
    duration_unit: "months",
  });
  const [objectiveSaving, setObjectiveSaving] = useState(false);
  const [contributionDrafts, setContributionDrafts] = useState<Record<number, string>>({});
  const [savingContributionId, setSavingContributionId] = useState<number | null>(null);
  const [recurringDrafts, setRecurringDrafts] = useState<Record<string, { amount: string; day: string; interval: string }>>({});
  const [savingRecurringMerchant, setSavingRecurringMerchant] = useState<string | null>(null);
  const [cutTargetDraft, setCutTargetDraft] = useState("");
  const [cutTargetMode, setCutTargetMode] = useState<BudgetCutTargetMode>("next");
  const [cutPlan, setCutPlan] = useState<BudgetCutPlan | null>(null);
  const [cutPlanLoading, setCutPlanLoading] = useState(false);
  const [cutPlanApplying, setCutPlanApplying] = useState(false);

  const sortedCategories = useMemo(
    () => [...categories].sort((a, b) => a.label.localeCompare(b.label, "it", { sensitivity: "base" })),
    [categories]
  );

  const budgetByCategory = useMemo(() => {
    const map: Record<string, CategoryBudgetRow> = {};
    monthlyBudgets.forEach((budget) => {
      map[budget.category_id] = budget;
    });
    return map;
  }, [monthlyBudgets]);

  const totalBudgeted = monthlyBudgets.reduce((sum, item) => sum + item.budget, 0);
  const totalActualOnBudgets = monthlyBudgets.reduce((sum, item) => sum + item.actual, 0);
  const watchedBudgets = monthlyBudgets.filter((item) => item.status === "watch" || item.status === "over").length;
  const totalRecurring = recurringExpenses.reduce((sum, item) => sum + item.monthly_equivalent, 0);
  const confirmedRecurring = recurringExpenses.filter((item) => item.is_confirmed);
  const suggestedRecurring = recurringExpenses.filter((item) => !item.is_confirmed);
  const fixedExpected = fixedVariableBreakdown?.fixed_expected ?? totalRecurring;
  const fixedPaid = fixedVariableBreakdown?.fixed_paid ?? 0;
  const unpaidExpected = fixedVariableBreakdown?.unpaid_expected ?? 0;
  const variableSpent = fixedVariableBreakdown?.variable_spent ?? 0;
  const plannedFreeMargin = totalBudgeted - fixedExpected - variableSpent;
  const commitDeleteObjective = useCallback(
    async (objectiveId: number) => {
      try {
        await onDeleteObjective(objectiveId);
      } catch (err) {
        setLocalError((err as Error).message || "Impossibile eliminare l’obiettivo.");
        throw err;
      }
    },
    [onDeleteObjective]
  );
  const {
    hiddenIds: hiddenObjectiveIds,
    request: requestDeleteObjective,
    toast: objectiveUndoToast,
  } = useUndoableDelete(commitDeleteObjective);
  const visibleObjectives = useMemo(
    () => savingsObjectives.filter((objective) => !hiddenObjectiveIds.has(objective.id)),
    [hiddenObjectiveIds, savingsObjectives]
  );

  const primaryObjective = visibleObjectives[0];
  const objectiveTarget = Number(objectiveDraft.target_amount);
  const objectiveDurationValue = Number(objectiveDraft.duration_value);
  const objectiveEstimate = useMemo(() => {
    if (!Number.isFinite(objectiveTarget) || objectiveTarget <= 0) return null;
    if (!Number.isFinite(objectiveDurationValue) || objectiveDurationValue <= 0) return null;
    if (objectiveDraft.duration_unit === "weeks") {
      return { amount: objectiveTarget / (objectiveDurationValue * 7), label: "al giorno" };
    }
    if (objectiveDraft.duration_unit === "months") {
      return { amount: objectiveTarget / (objectiveDurationValue * 4.345), label: "a settimana" };
    }
    return { amount: objectiveTarget / (objectiveDurationValue * 12), label: "al mese" };
  }, [objectiveDraft.duration_unit, objectiveDurationValue, objectiveTarget]);
  const objectiveEstimatedEndDate = addObjectiveDuration(
    objectiveDraft.start_date,
    objectiveDurationValue,
    objectiveDraft.duration_unit
  );

  const importantBudgetRows = useMemo(() => {
    const rows = sortedCategories.map((category) => ({ category, budget: budgetByCategory[category.id] }));
    if (showAllCategories) return rows;
    return rows.filter(({ category, budget }) => budget || category.type === "expense").slice(0, 12);
  }, [budgetByCategory, showAllCategories, sortedCategories]);

  const categoriesByType = useMemo(() => {
    const groups: Record<string, Array<{ category: CategoryInfo; budget?: CategoryBudgetRow }>> = {
      expense: [],
      income: [],
      saving: [],
      other: [],
    };
    importantBudgetRows.forEach((row) => {
      const key = row.category.type && groups[row.category.type] ? row.category.type : "other";
      groups[key].push(row);
    });
    return groups;
  }, [importantBudgetRows]);

  const handleBudgetCommit = (categoryId: string, rawValue: string) => {
    const trimmed = rawValue.trim();
    const existing = budgetByCategory[categoryId]?.budget;
    if (trimmed === "") {
      if (existing === undefined) return;
      onSetCategoryBudget(categoryId, null);
      setBudgetDrafts((prev) => {
        const next = { ...prev };
        delete next[categoryId];
        return next;
      });
      return;
    }
    const parsed = Number(trimmed);
    if (!Number.isFinite(parsed) || parsed < 0) {
      setLocalError("Budget non valido: usa un numero positivo.");
      return;
    }
    if (existing === parsed) {
      setBudgetDrafts((prev) => {
        const next = { ...prev };
        delete next[categoryId];
        return next;
      });
      return;
    }
    setLocalError(null);
    onSetCategoryBudget(categoryId, parsed);
    setBudgetDrafts((prev) => {
      const next = { ...prev };
      delete next[categoryId];
      return next;
    });
  };

  const handleCreateCutPlan = async () => {
    const target = Number(cutTargetDraft);
    if (!Number.isFinite(target) || target <= 0) {
      setLocalError("Inserisci un target mensile valido.");
      return;
    }
    setCutPlanLoading(true);
    setLocalError(null);
    try {
      setCutPlan(await onCreateBudgetCutPlan(target, cutTargetMode));
    } catch (err) {
      setLocalError((err as Error).message || "Impossibile creare il piano tagli.");
    } finally {
      setCutPlanLoading(false);
    }
  };

  const handleApplyCutPlan = async () => {
    const target = Number(cutTargetDraft);
    if (!Number.isFinite(target) || target <= 0) return;
    const confirmed = window.confirm(
      cutTargetMode === "current"
        ? "Applicare questi budget al mese corrente?"
        : "Applicare questi budget al mese prossimo?"
    );
    if (!confirmed) return;
    setCutPlanApplying(true);
    setLocalError(null);
    try {
      setCutPlan(await onApplyBudgetCutPlan(target, cutTargetMode));
    } catch (err) {
      setLocalError((err as Error).message || "Impossibile applicare il piano tagli.");
    } finally {
      setCutPlanApplying(false);
    }
  };

  const handleCreateObjective = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const name = objectiveDraft.name.trim();
    const target = Number(objectiveDraft.target_amount);
    if (!name || !Number.isFinite(target) || target <= 0) {
      setLocalError("Per l’obiettivo servono nome e importo target valido.");
      return;
    }
    if (!Number.isFinite(objectiveDurationValue) || objectiveDurationValue <= 0) {
      setLocalError("Scegli una durata valida per l’obiettivo.");
      return;
    }
    setLocalError(null);
    setObjectiveSaving(true);
    try {
      await onCreateObjective({
        name,
        target_amount: target,
        start_date: objectiveDraft.start_date || null,
        end_date: objectiveEstimatedEndDate,
        account_keyword: null,
      });
      setObjectiveDraft({
        name: "",
        target_amount: "",
        start_date: "",
        duration_value: "1",
        duration_unit: "months",
      });
    } catch (err) {
      setLocalError((err as Error).message || "Impossibile creare l’obiettivo.");
    } finally {
      setObjectiveSaving(false);
    }
  };

  const handleDeleteObjective = (objective: SavingsObjective) => {
    setLocalError(null);
    requestDeleteObjective(objective.id, `Obiettivo “${objective.name}” eliminato`);
  };

  const handleAddContribution = async (objectiveId: number) => {
    const amount = Number(contributionDrafts[objectiveId]);
    if (!Number.isFinite(amount) || amount <= 0) {
      setLocalError("Inserisci un importo accantonato valido.");
      return;
    }
    setSavingContributionId(objectiveId);
    setLocalError(null);
    try {
      await onAddObjectiveContribution(objectiveId, amount);
      setContributionDrafts((prev) => ({ ...prev, [objectiveId]: "" }));
    } catch (err) {
      setLocalError((err as Error).message || "Impossibile aggiornare l’accantonamento.");
    } finally {
      setSavingContributionId(null);
    }
  };

  const handleRecurringRule = async (item: RecurringExpenseCandidate, status: "confirmed" | "ignored") => {
    const draft = recurringDrafts[item.merchant_clean];
    const amount = draft?.amount ? Number(draft.amount) : item.average_amount;
    const day = draft?.day ? Number(draft.day) : item.expected_day;
    const interval = draft?.interval ? Number(draft.interval) : item.interval_months;
    if (status === "confirmed" && (!Number.isFinite(amount) || !Number.isFinite(day) || !Number.isFinite(interval))) {
      setLocalError("Importo o giorno ricorrenza non valido.");
      return;
    }
    setSavingRecurringMerchant(item.merchant_clean);
    setLocalError(null);
    try {
      await onSaveRecurringRule({
        merchant_clean: item.merchant_clean,
        status,
        expected_amount: status === "confirmed" ? amount : null,
        expected_day: status === "confirmed" ? day : null,
        interval_months: status === "confirmed" ? interval : null,
        category_id: status === "confirmed" ? item.category_id : null,
      });
    } catch (err) {
      setLocalError((err as Error).message || "Impossibile salvare la ricorrenza.");
    } finally {
      setSavingRecurringMerchant(null);
    }
  };

  const renderBudgetGroup = (title: string, rows: Array<{ category: CategoryInfo; budget?: CategoryBudgetRow }>) => {
    if (!rows.length) return null;
    return (
      <article className="planning-budget-group" key={title}>
        <h4>{title}</h4>
        <div className="planning-budget-list">
          {rows.map(({ category, budget }) => (
            <div className="planning-budget-row" key={category.id}>
              <div>
                <strong>{category.label}</strong>
                <span>{getTypeLabel(category.type)} · {budget ? getBudgetStatusLabel(budget.status) : "nessun limite"}</span>
              </div>
              <div className="planning-budget-meter">
                <div className="moneycoach-meter">
                  <span style={{ width: `${budget ? Math.min(budget.completion * 100, 100) : 0}%` }} />
                </div>
                <small>{budget ? `${formatCurrency(budget.actual)} / ${formatCurrency(budget.budget)}` : "—"}</small>
              </div>
              <input
                type="number"
                min="0"
                step="10"
                value={budgetDrafts[category.id] ?? (budget?.budget !== undefined ? String(budget.budget) : "")}
                onChange={(event) => setBudgetDrafts((prev) => ({ ...prev, [category.id]: event.target.value }))}
                onBlur={(event) => handleBudgetCommit(category.id, event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter") {
                    event.preventDefault();
                    handleBudgetCommit(category.id, event.currentTarget.value);
                  }
                }}
                placeholder="—"
              />
            </div>
          ))}
        </div>
      </article>
    );
  };

  const renderRecurringRow = (item: RecurringExpenseCandidate) => {
    const draft = recurringDrafts[item.merchant_clean] ?? {
      amount: String(item.average_amount),
      day: String(item.expected_day),
      interval: String(item.interval_months),
    };
    const isSaving = savingRecurringMerchant === item.merchant_clean;
    return (
      <article key={`${item.merchant_clean}-${item.category_id}`} className="recurring-settings-row recurring-settings-row--editable">
        <div>
          <strong>{item.merchant_clean}</strong>
          <span>
            {item.label} · {item.frequency_label} · rateo {formatCurrency(item.monthly_equivalent)}/mese · {item.paid_this_month ? "già visto" : "non ancora visto"}
          </span>
        </div>
        <label>
          Importo
          <input
            type="number"
            min="0"
            step="0.01"
            value={draft.amount}
            onChange={(event) => setRecurringDrafts((prev) => ({ ...prev, [item.merchant_clean]: { ...draft, amount: event.target.value } }))}
          />
        </label>
        <label>
          Giorno
          <input
            type="number"
            min="1"
            max="31"
            value={draft.day}
            onChange={(event) => setRecurringDrafts((prev) => ({ ...prev, [item.merchant_clean]: { ...draft, day: event.target.value } }))}
          />
        </label>
        <label>
          Frequenza
          <select
            value={draft.interval}
            onChange={(event) => setRecurringDrafts((prev) => ({ ...prev, [item.merchant_clean]: { ...draft, interval: event.target.value } }))}
          >
            <option value="1">Mensile</option>
            <option value="2">Bimestrale</option>
            <option value="4">Quadrimestrale</option>
            <option value="6">Semestrale</option>
            <option value="12">Annuale</option>
          </select>
        </label>
        <div className="recurring-actions">
          <button className="primary-button" type="button" disabled={isSaving} onClick={() => void handleRecurringRule(item, "confirmed")}>
            {item.is_confirmed ? "Aggiorna" : "Conferma"}
          </button>
          <button className="danger-button" type="button" disabled={isSaving} onClick={() => void handleRecurringRule(item, "ignored")}>
            Ignora
          </button>
        </div>
      </article>
    );
  };

  const errorMessage = localError ?? error;

  return (
    <section id="section-settings" className="settings-layout planning-layout planning-command-center">
      <article className="planning-hero-card planning-hero-card--command">
        <div>
          <p className="section-label">Pianificazione</p>
          <h2>Piano {String(month).padStart(2, "0")}/{year}</h2>
          <p>Qui prepari il mese: budget, fissi, obiettivi e tagli leggeri. La dashboard resta solo colpo d’occhio.</p>
        </div>
        <div className="planning-hero-stats">
          <span><strong>{formatCurrency(totalBudgeted)}</strong> budget impostato</span>
          <span><strong>{formatCurrency(fixedExpected)}</strong> fissi attesi</span>
          <span><strong>{formatCurrency(Math.max(plannedFreeMargin, 0))}</strong> margine stimato</span>
          <span><strong>{watchedBudgets}</strong> da guardare</span>
        </div>
      </article>

      <section className="planning-command-grid" aria-label="Sintesi pianificazione">
        <article className="planning-command-card planning-command-card--budget">
          <span>Piano mensile</span>
          <strong>{formatCurrency(totalActualOnBudgets)}</strong>
          <p>Speso sulle categorie con budget.</p>
        </article>
        <article className="planning-command-card planning-command-card--fixed">
          <span>Ricorrenze</span>
          <strong>{confirmedRecurring.length}/{recurringExpenses.length}</strong>
          <p>Confermate rispetto alle candidate.</p>
        </article>
        <article className="planning-command-card planning-command-card--variable">
          <span>Variabili</span>
          <strong>{formatCurrency(variableSpent)}</strong>
          <p>Area manovrabile per i tagli leggeri.</p>
        </article>
        <article className="planning-command-card planning-command-card--goal">
          <span>Obiettivo focus</span>
          <strong>{primaryObjective ? formatPercentage(primaryObjective.completion, 0) : "—"}</strong>
          <p>{primaryObjective ? primaryObjective.name : "Nessun obiettivo attivo."}</p>
        </article>
      </section>

      {errorMessage && <div className="error">{errorMessage}</div>}

      <div className="planning-tabs" role="tablist" aria-label="Sezioni pianificazione">
        <button type="button" className={activeTab === "plan" ? "active" : ""} onClick={() => setActiveTab("plan")}>Piano mensile</button>
        <button type="button" className={activeTab === "recurring" ? "active" : ""} onClick={() => setActiveTab("recurring")}>Ricorrenze</button>
        <button type="button" className={activeTab === "objectives" ? "active" : ""} onClick={() => setActiveTab("objectives")}>Obiettivi</button>
        <button type="button" className={activeTab === "cuts" ? "active" : ""} onClick={() => setActiveTab("cuts")}>Tagli leggeri</button>
      </div>

      {activeTab === "plan" && (
        <article className="card settings-card planning-card planning-tab-panel">
          <header className="settings-header planning-section-header">
            <div>
              <p className="section-label">Piano mensile</p>
              <h3>Distribuzione del mese</h3>
              <p className="settings-helper">Budget modificabili per {String(month).padStart(2, "0")}/{year}. I dettagli di analisi restano in Budget.</p>
            </div>
            <button className="ghost-button" type="button" onClick={() => setShowAllCategories((value) => !value)}>
              {showAllCategories ? "Mostra compatto" : "Mostra tutte"}
            </button>
          </header>

          <div className="planning-allocation-grid">
            <div><span>Budget totale</span><strong>{formatCurrency(totalBudgeted)}</strong></div>
            <div><span>Fissi attesi</span><strong>{formatCurrency(fixedExpected)}</strong></div>
            <div><span>Variabili spese</span><strong>{formatCurrency(variableSpent)}</strong></div>
            <div><span>Margine stimato</span><strong className={plannedFreeMargin >= 0 ? "positive" : "negative"}>{formatCurrency(plannedFreeMargin)}</strong></div>
          </div>

          {(loading && !sortedCategories.length) && <SkeletonList rows={6} label="Caricamento categorie…" />}
          {sortedCategories.length ? (
            <div className="planning-budget-groups">
              {renderBudgetGroup("Spese", categoriesByType.expense)}
              {renderBudgetGroup("Risparmio", categoriesByType.saving)}
              {renderBudgetGroup("Entrate", categoriesByType.income)}
              {renderBudgetGroup("Altro", categoriesByType.other)}
            </div>
          ) : (
            !loading && <p>Nessuna categoria salvata.</p>
          )}
        </article>
      )}

      {activeTab === "recurring" && (
        <article className="card settings-card planning-card planning-tab-panel">
          <header className="settings-header planning-section-header">
            <div>
              <p className="section-label">Ricorrenze</p>
              <h3>Fissi e candidate da confermare</h3>
              <p className="settings-helper">Tutto ciò che è prevedibile sta qui, separato dalle spese variabili.</p>
            </div>
          </header>
          <div className="recurring-breakdown-grid">
            <div><span>Fissi previsti</span><strong>{formatCurrency(fixedExpected)}</strong></div>
            <div><span>Fissi pagati</span><strong>{formatCurrency(fixedPaid)}</strong></div>
            <div><span>Ancora attesi</span><strong>{formatCurrency(unpaidExpected)}</strong></div>
            <div><span>Spese variabili</span><strong>{formatCurrency(variableSpent)}</strong></div>
          </div>

          <div className="planning-split-list">
            <section>
              <h4>Confermate</h4>
              <div className="recurring-settings-list">
                {confirmedRecurring.length ? confirmedRecurring.map(renderRecurringRow) : <p className="summary-empty">Nessuna ricorrenza confermata.</p>}
              </div>
            </section>
            <section>
              <h4>Da confermare</h4>
              <div className="recurring-settings-list">
                {suggestedRecurring.length ? suggestedRecurring.map(renderRecurringRow) : <p className="summary-empty">Nessuna candidata automatica.</p>}
              </div>
            </section>
          </div>
        </article>
      )}

      {activeTab === "objectives" && (
        <article className="card settings-card planning-card planning-tab-panel">
          <header className="settings-header planning-section-header">
            <div>
              <p className="section-label">Obiettivi</p>
              <h3>Risparmio con destinazione</h3>
              <p className="settings-helper">Scegli target, data di partenza e durata: ti mostro quanto accantonare nel ritmo giusto.</p>
            </div>
          </header>

          <form className="settings-form objective-form planning-objective-form" onSubmit={handleCreateObjective}>
            <label>Nome<input value={objectiveDraft.name} onChange={(event) => setObjectiveDraft((prev) => ({ ...prev, name: event.target.value }))} placeholder="Weekend fuori porta" /></label>
            <label>Target<input type="number" min="0" step="10" value={objectiveDraft.target_amount} onChange={(event) => setObjectiveDraft((prev) => ({ ...prev, target_amount: event.target.value }))} placeholder="1200" /></label>
            <label>
              Dal
              <input
                ref={objectiveStartDateRef}
                type="date"
                value={objectiveDraft.start_date}
                onClick={() => objectiveStartDateRef.current?.showPicker?.()}
                onFocus={() => objectiveStartDateRef.current?.showPicker?.()}
                onChange={(event) => setObjectiveDraft((prev) => ({ ...prev, start_date: event.target.value }))}
              />
            </label>
            <label>
              Per
              <select
                value={objectiveDraft.duration_value}
                onChange={(event) => setObjectiveDraft((prev) => ({ ...prev, duration_value: event.target.value }))}
              >
                {[1, 2, 3, 4, 5].map((value) => <option key={value} value={value}>{value}</option>)}
              </select>
            </label>
            <label>
              Periodo
              <select
                value={objectiveDraft.duration_unit}
                onChange={(event) => setObjectiveDraft((prev) => ({ ...prev, duration_unit: event.target.value as ObjectiveDurationUnit }))}
              >
                <option value="weeks">Settimane</option>
                <option value="months">Mesi</option>
                <option value="years">Anni</option>
              </select>
            </label>
            <button className="primary-button" type="submit" disabled={objectiveSaving}>{objectiveSaving ? "Salvo..." : "Crea obiettivo"}</button>
          </form>

          {objectiveEstimate && (
            <aside className="objective-estimate-card">
              <span>Stima accantonamento</span>
              <strong>{formatCurrency(objectiveEstimate.amount)} {objectiveEstimate.label}</strong>
              <small>
                {objectiveEstimatedEndDate
                  ? `Se parti dal ${objectiveDraft.start_date}, arrivi circa al ${objectiveEstimatedEndDate}.`
                  : "Scegli una data di partenza per vedere anche la scadenza stimata."}
              </small>
            </aside>
          )}

          <div className="objectives-list planning-objective-grid">
            {visibleObjectives.map((objective) => (
              <article key={objective.id} className="objective-row planning-objective-card">
                <div>
                  <strong>{objective.name}</strong>
                  <span>{formatCurrency(objective.progress_amount)} / {formatCurrency(objective.target_amount)} · mancano {formatCurrency(objective.remaining_amount)}</span>
                  <div className="moneycoach-meter"><span style={{ width: `${Math.min(objective.completion * 100, 100)}%` }} /></div>
                  {objective.end_date && <small>Scadenza stimata: {objective.end_date}</small>}
                </div>
                <div className="objective-contribution-row">
                  <input
                    type="number"
                    min="0"
                    step="10"
                    value={contributionDrafts[objective.id] ?? ""}
                    onChange={(event) => setContributionDrafts((prev) => ({ ...prev, [objective.id]: event.target.value }))}
                    onKeyDown={(event) => {
                      if (event.key === "Enter") {
                        event.preventDefault();
                        void handleAddContribution(objective.id);
                      }
                    }}
                    placeholder="Accantonato €"
                  />
                  <button
                    className="primary-button"
                    type="button"
                    disabled={savingContributionId === objective.id || !contributionDrafts[objective.id]}
                    onClick={() => void handleAddContribution(objective.id)}
                  >
                    {savingContributionId === objective.id ? "Aggiorno..." : "Aggiungi"}
                  </button>
                </div>
                <button className="danger-button" type="button" onClick={() => handleDeleteObjective(objective)}>
                  Elimina
                </button>
              </article>
            ))}
            {!visibleObjectives.length && <p className="summary-empty">Nessun obiettivo creato.</p>}
          </div>
        </article>
      )}

      {activeTab === "cuts" && (
        <article className="card settings-card budget-cut-card planning-card planning-card--coach planning-tab-panel">
          <header className="settings-header planning-section-header">
            <div>
              <p className="section-label">Piano di spesa</p>
              <h3>Tagli leggeri per il mese prossimo</h3>
              <p className="settings-helper">Inserisci una spesa target: il piano usa la spesa del mese precedente come base e propone micro-tagli sulle categorie variabili.</p>
            </div>
          </header>
          <div className="budget-cut-controls planning-cut-controls">
            <label>
              Applica a
              <select
                value={cutTargetMode}
                onChange={(event) => {
                  setCutTargetMode(event.target.value as BudgetCutTargetMode);
                  setCutPlan(null);
                }}
              >
                <option value="current">Mese corrente</option>
                <option value="next">Mese successivo</option>
              </select>
            </label>
            <label>
              Target spesa
              <input type="number" min="0" step="10" value={cutTargetDraft} onChange={(event) => setCutTargetDraft(event.target.value)} placeholder="Es. 900" />
            </label>
            <button type="button" className="primary-button" onClick={() => void handleCreateCutPlan()} disabled={cutPlanLoading}>{cutPlanLoading ? "Analisi..." : "Suggerisci tagli"}</button>
            <button type="button" className="ghost-button" onClick={() => void handleApplyCutPlan()} disabled={!cutPlan?.suggestions.length || cutPlanApplying}>{cutPlanApplying ? "Applico..." : "Applica ai budget"}</button>
          </div>
          {cutPlan && (
            <div className="budget-cut-result">
              <div className="recurring-breakdown-grid">
                <div><span>Budget attuale</span><strong>{formatCurrency(cutPlan.current_budget_total)}</strong></div>
                <div><span>Target</span><strong>{formatCurrency(cutPlan.target_total)}</strong></div>
                <div><span>Taglio richiesto</span><strong>{formatCurrency(cutPlan.cut_needed)}</strong></div>
                <div><span>Dopo tagli</span><strong>{formatCurrency(cutPlan.projected_total_after_cuts)}</strong></div>
              </div>
              <p className="settings-helper">{cutPlan.message}</p>
              {cutPlan.suggestions.length ? (
                <div className="budget-cut-list">
                  {cutPlan.suggestions.map((item) => (
                    <article key={item.category_id} className="budget-cut-row">
                      <div><strong>{item.label}</strong><span>{item.reason}</span></div>
                      <div><span>{formatCurrency(item.current_budget)} → {formatCurrency(item.suggested_budget)}</span><strong>-{formatCurrency(item.cut_amount)} · {item.difficulty}</strong></div>
                    </article>
                  ))}
                </div>
              ) : null}
            </div>
          )}
        </article>
      )}
      <UndoToast {...objectiveUndoToast} />
    </section>
  );
};
