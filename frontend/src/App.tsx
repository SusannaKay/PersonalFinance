import React, { useCallback, useEffect, useMemo, useState } from "react";
import "./App.css";
import DashboardHeader from "./components/dashboard/DashboardHeader";
import MonthlyNetCalendar from "./components/dashboard/MonthlyNetCalendar";
import AnalysisPage from "./components/analysis/AnalysisPage";
import QuickActionsPanel from "./components/dashboard/QuickActionsPanel";
import BudgetPage from "./components/budget/BudgetPage";
import TransactionsPage from "./components/transactions/TransactionsPage";
import { Modal } from "./components/common/Modal";
import { useRetainedValue } from "./hooks/useRetainedValue";
import type {
  BudgetRow,
  CategoryBudgetRow,
  MonthlyCategorySummary,
  RecurringExpenseCandidate,
  SavingsObjective,
} from "./api";
import { CategoriesSettingsPage } from "./components/settings/CategoriesSettingsPage";
import { FinancialPlanningPage } from "./components/settings/FinancialPlanningPage";
import { formatCurrency, formatPercentage, listOf, MONTH_LABELS, shortDate } from "./utils/formatting";
import { useCategories } from "./hooks/useCategories";
import { useCategoryMerchants } from "./hooks/useCategoryMerchants";
import { useMonthlyBudgets } from "./hooks/useMonthlyBudgets";
import { useMonthlySummary } from "./hooks/useMonthlySummary";
import { useRecurringRules } from "./hooks/useRecurringRules";
import { useSavingsObjectives } from "./hooks/useSavingsObjectives";
import { SkeletonList } from "./components/common/Skeleton";

type CategorySummary = {
  category: string;
  count: number;
  amount_sum: number;
};

type CleanedRowSample = {
  date: string | null;
  merchant_raw: string | null;
  merchant_clean: string | null;
  amount: number | null;
  category: string | null;
  source_file: string | null;
};

type CleanResponse = {
  total_transactions: number;
  readable_merchants: number;
  readable_ratio: number;
  category_summary: CategorySummary[];
  sample: CleanedRowSample[];
  report_url?: string | null;
  csv_url?: string | null;
};

type ColumnMappingField = {
  field: string;
  label: string;
  required: boolean;
  current_column: string | null;
  needs_selection: boolean;
};

type ColumnMappingSetup = {
  filename: string;
  signature: string;
  columns: string[];
  mapping: Record<string, string>;
  fields: ColumnMappingField[];
  missing_fields: string[];
};

type MappingRequiredDetail = {
  code: "column_mapping_required";
  message: string;
  setups: ColumnMappingSetup[];
};

const clampPaydayToMonth = (year: number, monthIndex: number, paydayDay: number) => {
  const lastDay = new Date(year, monthIndex + 1, 0).getDate();
  return Math.min(Math.max(paydayDay, 1), lastDay);
};

const buildPaydayInfo = (paydayDay: number) => {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const displayMonthDays = new Date(today.getFullYear(), today.getMonth() + 1, 0).getDate();
  const todayDay = today.getDate();
  const makeDate = (year: number, monthIndex: number) => {
    const day = clampPaydayToMonth(year, monthIndex, paydayDay);
    return new Date(year, monthIndex, day);
  };
  let payday = makeDate(today.getFullYear(), today.getMonth());
  if (payday < today) {
    payday = makeDate(today.getFullYear(), today.getMonth() + 1);
  }
  const daysRemaining = Math.max(0, Math.round((payday.getTime() - today.getTime()) / 86_400_000));
  return { payday, daysRemaining, displayMonthDays, todayDay };
};

const formatPaydayDate = (date: Date) => {
  return date.toLocaleDateString("it-IT", { day: "2-digit", month: "long" }).toUpperCase();
};

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8001";
const CLEAN_API_URL = `${API_BASE_URL}/clean`;

const resolveApiAssetUrl = (path: string) => {
  if (path.startsWith("http://") || path.startsWith("https://")) {
    return path;
  }
  return `${API_BASE_URL}${path}`;
};

const NAV_ITEMS = ["Dashboard", "Pianificazione", "Budget", "Transactions", "Analisi", "Settings"];

const NAV_META: Record<string, { icon: string; helper: string }> = {
  Dashboard: { icon: "⌂", helper: "Stato mese" },
  Pianificazione: { icon: "◌", helper: "Budget e obiettivi" },
  Budget: { icon: "▤", helper: "Categorie" },
  Transactions: { icon: "≡", helper: "Movimenti" },
  Analisi: { icon: "✦", helper: "Dove risparmiare" },
  Settings: { icon: "⚙", helper: "Setup tecnico" },
};

const SECTION_ANCHORS: Record<string, string> = {
  Dashboard: "section-dashboard",
  Pianificazione: "section-planning",
  Budget: "section-budget",
  Transactions: "section-transactions",
  Analisi: "section-analysis",
  Settings: "section-settings",
};

const monthOptions = MONTH_LABELS;

const isMappingRequiredDetail = (detail: unknown): detail is MappingRequiredDetail => {
  if (!detail || typeof detail !== "object") return false;
  const candidate = detail as Partial<MappingRequiredDetail>;
  return candidate.code === "column_mapping_required" && Array.isArray(candidate.setups);
};

const buildInitialColumnMappings = (setups: ColumnMappingSetup[]): Record<string, Record<string, string>> => {
  const next: Record<string, Record<string, string>> = {};
  setups.forEach((setup) => {
    next[setup.signature] = { ...setup.mapping };
    setup.fields.forEach((field) => {
      if (!(field.field in next[setup.signature])) {
        next[setup.signature][field.field] = field.current_column ?? "";
      }
    });
  });
  return next;
};

const buildBudgetRows = (
  entries: MonthlyCategorySummary[],
  type: "income" | "expense",
  persistedBudgets: Record<string, CategoryBudgetRow>
): BudgetRow[] => {
  return entries
    .map((entry) => {
      const actual = Math.abs(entry.amount_sum);
      const persistedBudget = persistedBudgets[entry.category_id];
      const budget = persistedBudget ? persistedBudget.budget : null;
      const difference = budget === null
        ? null
        : type === "income"
          ? actual - budget
          : budget - actual;
      const completion = budget && budget > 0 ? actual / budget : null;
      return {
        category_id: entry.category_id,
        label: entry.label,
        actual,
        budget,
        difference,
        completion,
        type,
      } satisfies BudgetRow;
    })
    .sort((a, b) => b.actual - a.actual);
};

const App: React.FC = () => {
  const {
    categories,
    loading: categoryListLoading,
    error: categoryListError,
    handleCreateCategory,
    handleUpdateCategory,
    handleDeleteCategory,
  } = useCategories(API_BASE_URL);

  const {
    savingsObjectives,
    refreshSavingsObjectives,
    handleCreateObjective,
    handleDeleteObjective,
    handleAddObjectiveContribution,
  } = useSavingsObjectives(API_BASE_URL);

  const now = new Date();
  const [summaryYear, setSummaryYear] = useState(now.getFullYear());
  const [summaryMonth, setSummaryMonth] = useState(now.getMonth() + 1);

  const {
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
  } = useMonthlySummary(API_BASE_URL, summaryYear, summaryMonth);
  // Mantiene il contenuto del giorno visibile mentre il modale si chiude.
  const shownDaily = useRetainedValue(dailyTransactions);

  const {
    monthlyBudgets,
    refreshMonthlyBudgets,
    handleSetCategoryBudget,
    handleCreateBudgetCutPlan,
    handleApplyBudgetCutPlan,
  } = useMonthlyBudgets(API_BASE_URL, summaryYear, summaryMonth);

  const {
    recurringExpenses,
    fixedVariableBreakdown,
    refreshRecurring,
    handleSaveRecurringRule,
  } = useRecurringRules(API_BASE_URL, summaryYear, summaryMonth);

  const [files, setFiles] = useState<File[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<CleanResponse | null>(null);
  const [showUploadModal, setShowUploadModal] = useState(false);
  const [columnMappingSetups, setColumnMappingSetups] = useState<ColumnMappingSetup[]>([]);
  const [columnMappings, setColumnMappings] = useState<Record<string, Record<string, string>>>({});

  const [activeNav, setActiveNav] = useState("Dashboard");
  const [planningPanelsError, setPlanningPanelsError] = useState<string | null>(null);
  const [showObjectiveModal, setShowObjectiveModal] = useState(false);
  const [dashboardObjectiveDraft, setDashboardObjectiveDraft] = useState({
    name: "",
    target_amount: "",
    end_date: "",
    account_keyword: "",
  });
  const [dashboardObjectiveSaving, setDashboardObjectiveSaving] = useState(false);
  const [dashboardObjectiveError, setDashboardObjectiveError] = useState<string | null>(null);
  const [transactionsInitialCategoryId, setTransactionsInitialCategoryId] = useState<string | null>(null);

  const scrollToSection = (navItem: string) => {
    const targetId = SECTION_ANCHORS[navItem];
    if (!targetId) return;
    const section = document.getElementById(targetId);
    if (section) {
      section.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  };

  const handleNavClick = (navItem: string) => {
    setActiveNav(navItem);
    scrollToSection(navItem);
  };

  const handleFileChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    if (event.target.files) {
      setError(null);
      setColumnMappingSetups([]);
      setColumnMappings({});
      setFiles(Array.from(event.target.files));
      event.target.value = "";
    }
  };

  const handleOpenUploadDialog = () => {
    setShowUploadModal(true);
  };

  const handleCloseUploadDialog = () => {
    setShowUploadModal(false);
    setFiles([]);
    setColumnMappingSetups([]);
    setColumnMappings({});
  };

  const handleColumnMappingChange = (signature: string, field: string, value: string) => {
    setColumnMappings((prev) => ({
      ...prev,
      [signature]: {
        ...(prev[signature] ?? {}),
        [field]: value,
      },
    }));
  };

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);

    if (!files.length) {
      setError("Seleziona almeno un CSV.");
      return;
    }

    setLoading(true);
    setData(null);

    try {
      const formData = new FormData();
      files.forEach((file) => formData.append("files", file));
      if (columnMappingSetups.length > 0) {
        formData.append("mappings", JSON.stringify(columnMappings));
      }

      const response = await fetch(CLEAN_API_URL, {
        method: "POST",
        body: formData,
      });

      if (!response.ok) {
        const payload = await response
          .json()
          .catch(() => ({ detail: "Errore sconosciuto" }));
        if (response.status === 409 && isMappingRequiredDetail(payload.detail)) {
          setColumnMappingSetups(payload.detail.setups);
          setColumnMappings(buildInitialColumnMappings(payload.detail.setups));
          setError(payload.detail.message);
          return;
        }
        throw new Error(payload.detail || "Impossibile pulire i file.");
      }

      const json: CleanResponse = await response.json();
      setData(json);
      setColumnMappingSetups([]);
      setColumnMappings({});
      try {
        await refreshSummaryData();
      } catch (summaryErr) {
        setSummaryError((summaryErr as Error).message);
      }
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  };

  const refreshSummaryData = useCallback(async () => {
    const [summary, budgets, recurring, objectives] = await Promise.all([
      refreshSummaryOnly(),
      refreshMonthlyBudgets().catch((err) => {
        setPlanningPanelsError((err as Error).message);
        return [] as CategoryBudgetRow[];
      }),
      refreshRecurring().catch((err) => {
        setPlanningPanelsError((err as Error).message);
        return { recurring: [] as RecurringExpenseCandidate[], breakdown: null };
      }),
      refreshSavingsObjectives().catch((err) => {
        setPlanningPanelsError((err as Error).message);
        return [] as SavingsObjective[];
      }),
    ]);
    if (budgets.length || recurring.recurring.length || objectives.length) {
      setPlanningPanelsError(null);
    }
    return summary;
  }, [refreshSummaryOnly, refreshMonthlyBudgets, refreshRecurring, refreshSavingsObjectives]);

  const {
    selectedCategory,
    categoryMerchants,
    categoryMerchantsLoading,
    categoryMerchantsError,
    reassignSelections,
    reassigningMerchant,
    reassignError,
    handleCategorySelect,
    handleReassignSelectionChange,
    handleReassign,
    resetSelection: resetCategorySelection,
  } = useCategoryMerchants(API_BASE_URL, summaryYear, summaryMonth, refreshSummaryData);

  const handleDashboardObjectiveSubmit = useCallback(
    async (event: React.FormEvent<HTMLFormElement>) => {
      event.preventDefault();
      const name = dashboardObjectiveDraft.name.trim();
      const target = Number(dashboardObjectiveDraft.target_amount);
      if (!name || !Number.isFinite(target) || target <= 0) {
        setDashboardObjectiveError("Inserisci nome e importo target valido.");
        return;
      }
      setDashboardObjectiveSaving(true);
      setDashboardObjectiveError(null);
      try {
        await handleCreateObjective({
          name,
          target_amount: target,
          start_date: null,
          end_date: dashboardObjectiveDraft.end_date || null,
          account_keyword: dashboardObjectiveDraft.account_keyword.trim() || null,
        });
        setDashboardObjectiveDraft({
          name: "",
          target_amount: "",
          end_date: "",
          account_keyword: "",
        });
        setShowObjectiveModal(false);
      } catch (err) {
        setDashboardObjectiveError((err as Error).message || "Impossibile creare l’obiettivo.");
      } finally {
        setDashboardObjectiveSaving(false);
      }
    },
    [dashboardObjectiveDraft, handleCreateObjective]
  );

  const closeObjectiveModal = () => {
    if (dashboardObjectiveSaving) return;
    setShowObjectiveModal(false);
    setDashboardObjectiveError(null);
  };

  const handleSummaryLoad = useCallback(async () => {
    setSummaryError(null);
    resetCategorySelection();
    try {
      await refreshSummaryData();
    } catch (err) {
      setSummaryError((err as Error).message);
      setSummaryData(null);
      }
  }, [refreshSummaryData, resetCategorySelection, setSummaryData, setSummaryError]);
  useEffect(() => {
    if (availableYears.length && !availableYears.includes(summaryYear)) {
      setSummaryYear(availableYears[0]);
    }
  }, [availableYears, summaryYear]);

  useEffect(() => {
    void handleSummaryLoad();
  }, [handleSummaryLoad]);

  const monthlyBudgetByCategory = useMemo(() => {
    const map: Record<string, CategoryBudgetRow> = {};
    monthlyBudgets.forEach((budget) => {
      map[budget.category_id] = budget;
    });
    return map;
  }, [monthlyBudgets]);

  const incomeBudgetRows = useMemo(() => {
    if (!summaryData) return [] as BudgetRow[];
    const entries = summaryData.by_category.filter((item) => item.amount_sum > 0);
    return buildBudgetRows(entries, "income", monthlyBudgetByCategory);
  }, [summaryData, monthlyBudgetByCategory]);

  const expenseBudgetRows = useMemo(() => {
    if (!summaryData) return [] as BudgetRow[];
    const entries = summaryData.by_category.filter((item) => item.amount_sum < 0);
    return buildBudgetRows(entries, "expense", monthlyBudgetByCategory);
  }, [summaryData, monthlyBudgetByCategory]);

  const totalIncome = summaryData?.total_income ?? 0;
  const totalExpenses = Math.abs(summaryData?.total_expenses ?? 0);
  const netResult = summaryData?.net ?? 0;
  const recurringTotal = recurringExpenses.reduce((sum, item) => sum + item.monthly_equivalent, 0);
  const fixedExpected = fixedVariableBreakdown?.fixed_expected ?? recurringTotal;
  const fixedPaid = fixedVariableBreakdown?.fixed_paid ?? 0;
  const variableSpent = fixedVariableBreakdown?.variable_spent ?? Math.max(totalExpenses - fixedPaid, 0);
  const unpaidFixed = fixedVariableBreakdown?.unpaid_expected ?? Math.max(fixedExpected - fixedPaid, 0);
  const topBudgetAlerts = monthlyBudgets
    .filter((row) => row.status !== "on_track")
    .sort((a, b) => b.completion - a.completion)
    .slice(0, 3);
  const warmBudgetRows = monthlyBudgets
    .filter((row) => row.status === "on_track")
    .sort((a, b) => b.completion - a.completion)
    .slice(0, Math.max(0, 3 - topBudgetAlerts.length));
  const narrativeBudgetRows = [...topBudgetAlerts, ...warmBudgetRows].slice(0, 3);
  const primaryObjective = savingsObjectives[0];
  const objectiveProgress = primaryObjective ? Math.min(Math.max(primaryObjective.completion, 0), 1) : 0;
  const narrativeTone =
    topBudgetAlerts.some((row) => row.status === "over")
      ? "Ci sono budget da sistemare: parti da una categoria, non da tutto il mese."
      : unpaidFixed > 0
      ? "Ci sono ancora fissi attesi: tienili separati dalle spese variabili."
      : netResult < 0
      ? "Mese in rosso, ma ora fissi e variabili sono più leggibili."
      : "Mese sotto controllo: mantieni budget e fissi aggiornati.";
  const paydayInfo = useMemo(() => buildPaydayInfo(appSettings.payday_day), [appSettings.payday_day]);
  const paydayDots = Array.from({ length: paydayInfo.displayMonthDays });

  const unallocatedAmount = summaryData?.by_category.find(
    (row) => row.category_id === "unknown"
  )?.amount_sum;

  const accountInitial = appSettings.account_holder.trim().charAt(0).toUpperCase();

  const burnRate = totalIncome === 0 ? 0 : totalExpenses / totalIncome;
  const zeroSpendDays = summaryData?.zero_spend_days ?? 0;
  const estimatedSaved = summaryData?.estimated_zero_spend_saving ?? 0;

  const highlightCards = [
    {
      label: "Income vs Expense",
      value: `${formatCurrency(totalIncome)} / ${formatCurrency(totalExpenses)}`,
      helper: `Burn rate ${formatPercentage(burnRate)}`,
    },
    {
      label: "Zero-spent days",
      value: `${zeroSpendDays}`,
      helper:
        zeroSpendDays > 0 && estimatedSaved > 0
          ? `Risparmio stimato: ${formatCurrency(estimatedSaved)}`
          : "Carica il mese per vedere i giorni senza spesa",
    },
  ];

  const handleBudgetRowClick = (categoryId: string) => {
    if (!summaryData) return;
    const target = summaryData.by_category.find((item) => item.category_id === categoryId);
    if (target) {
      handleCategorySelect(target);
    }
  };
  const handlePreviousMonth = () => {
    setSummaryMonth((current) => {
      if (current === 1) {
        setSummaryYear((yearValue) => yearValue - 1);
        return 12;
      }
      return current - 1;
    });
  };

  const handleNextMonth = () => {
    setSummaryMonth((current) => {
      if (current === 12) {
        setSummaryYear((yearValue) => yearValue + 1);
        return 1;
      }
      return current + 1;
    });
  };

  const dailyNet = summaryData?.daily_net ?? [];
  const excluded = summaryData?.excluded;
  const moreTransfers = excluded ? excluded.transfers_count - excluded.transfers.length : 0;

  return (
    <div className="app-shell">
      <header className="nav-bar">
        <div className="brand">
          <div className="logo-dot" />
          <div>
            <p className="brand-title">Personal Finance</p>
            <p className="brand-subtitle">Sul tuo Mac</p>
          </div>
        </div>
        <nav className="nav-tabs">
          {NAV_ITEMS.map((item) => {
            const meta = NAV_META[item];
            return (
              <button
                key={item}
                className={`nav-tab${activeNav === item ? " active" : ""}`}
                type="button"
                onClick={() => handleNavClick(item)}
              >
                <span className="nav-tab__icon">{meta.icon}</span>
                <span className="nav-tab__text">
                  <strong>{item}</strong>
                  <small>{meta.helper}</small>
                </span>
              </button>
            );
          })}
        </nav>
        <div className="nav-actions">
          <div className="pill success">
            {unallocatedAmount && Math.abs(unallocatedAmount) > 0
              ? `${formatCurrency(Math.abs(unallocatedAmount))} unallocated`
              : "0 unallocated items"}
          </div>
          <button type="button" className="nav-quick-add" onClick={handleOpenUploadDialog}>
            + Importa
          </button>
          {accountInitial && <div className="avatar">{accountInitial}</div>}
        </div>
      </header>

      <Modal
        open={showUploadModal}
        onClose={handleCloseUploadDialog}
        sheetClassName="modal-sheet--wide"
        labelledBy="upload-modal-title"
      >
            <header className="daily-transactions-header">
              <h3 id="upload-modal-title" style={{ margin: 0 }}>Carica estratti</h3>
              <button type="button" className="ghost-button" onClick={handleCloseUploadDialog}>
                Chiudi
              </button>
            </header>
            <QuickActionsPanel
              handleFileChange={handleFileChange}
              handleSubmit={handleSubmit}
              files={files}
              loading={loading}
              error={error}
              columnMappingSetups={columnMappingSetups}
              columnMappings={columnMappings}
              onColumnMappingChange={handleColumnMappingChange}
              data={
                data
                  ? {
                      total_transactions: data.total_transactions,
                      readable_ratio: data.readable_ratio,
                    }
                  : null
              }
            />
      </Modal>

      <Modal open={!!dailyTransactions} onClose={closeDailyTransactions} labelledBy="daily-modal-title">
        {shownDaily && (
          <>
            <header className="daily-transactions-header">
              <div>
                <p className="section-label">Transazioni giorno</p>
                <h3 id="daily-modal-title">{shownDaily.date.split("-").reverse().join("/")}</h3>
              </div>
              <button type="button" className="ghost-button" onClick={closeDailyTransactions}>
                Chiudi
              </button>
            </header>

            <div className="daily-transactions-summary">
              <span><strong>{formatCurrency(shownDaily.total_income)}</strong> entrate</span>
              <span><strong>{formatCurrency(Math.abs(shownDaily.total_expenses))}</strong> uscite</span>
              <span className={shownDaily.net >= 0 ? "positive" : "negative"}>
                <strong>{formatCurrency(shownDaily.net)}</strong> netto
              </span>
            </div>

            {dailyTransactionsLoading && <SkeletonList rows={3} label="Carico transazioni…" />}
            {dailyTransactionsError && <p className="form-error">{dailyTransactionsError}</p>}

            {!dailyTransactionsLoading && !shownDaily.transactions.length && !dailyTransactionsError && (
              <p className="summary-empty">Nessuna transazione in questa data.</p>
            )}

            {!!shownDaily.transactions.length && (
              <div className="daily-transactions-list">
                {shownDaily.transactions.map((transaction) => {
                  const isIncome = transaction.transaction_type === "income";
                  const isExpense = transaction.transaction_type === "expense";
                  return (
                    <article key={transaction.id} className="daily-transaction-row">
                      <div>
                        <strong>{transaction.merchant_clean || transaction.merchant_raw || "Movimento"}</strong>
                        <span>
                          {transaction.category_label} · {transaction.transaction_type}
                          {transaction.tags.length ? ` · ${transaction.tags.join(", ")}` : ""}
                        </span>
                      </div>
                      <strong className={isIncome ? "positive" : isExpense ? "negative" : "neutral"}>
                        {formatCurrency(transaction.amount)}
                      </strong>
                    </article>
                  );
                })}
              </div>
            )}
          </>
        )}
      </Modal>

      <Modal
        open={showObjectiveModal}
        onClose={closeObjectiveModal}
        sheetClassName="objective-modal-sheet"
        labelledBy="objective-modal-title"
      >
            <header className="daily-transactions-header">
              <div>
                <p className="section-label">Nuovo obiettivo</p>
                <h3 id="objective-modal-title">Imposta dalla dashboard</h3>
              </div>
              <button type="button" className="ghost-button" onClick={closeObjectiveModal}>
                Chiudi
              </button>
            </header>

            <form className="objective-modal-form" onSubmit={handleDashboardObjectiveSubmit}>
              <label>
                Nome obiettivo
                <input
                  type="text"
                  value={dashboardObjectiveDraft.name}
                  placeholder="Es. Fondo emergenza"
                  onChange={(event) =>
                    setDashboardObjectiveDraft((prev) => ({ ...prev, name: event.target.value }))
                  }
                  autoFocus
                />
              </label>
              <label>
                Importo target
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  value={dashboardObjectiveDraft.target_amount}
                  placeholder="Es. 1500"
                  onChange={(event) =>
                    setDashboardObjectiveDraft((prev) => ({ ...prev, target_amount: event.target.value }))
                  }
                />
              </label>
              <label>
                Scadenza opzionale
                <input
                  type="date"
                  value={dashboardObjectiveDraft.end_date}
                  onChange={(event) =>
                    setDashboardObjectiveDraft((prev) => ({ ...prev, end_date: event.target.value }))
                  }
                />
              </label>
              <label>
                Keyword conto opzionale
                <input
                  type="text"
                  value={dashboardObjectiveDraft.account_keyword}
                  placeholder="Es. salvadanaio"
                  onChange={(event) =>
                    setDashboardObjectiveDraft((prev) => ({ ...prev, account_keyword: event.target.value }))
                  }
                />
              </label>
              {dashboardObjectiveError && <p className="form-error">{dashboardObjectiveError}</p>}
              <button type="submit" className="primary-button" disabled={dashboardObjectiveSaving}>
                {dashboardObjectiveSaving ? "Salvataggio..." : "Salva obiettivo"}
              </button>
            </form>
      </Modal>

      <main className="dashboard">
        <DashboardHeader
          title={activeNav}
          selectedYear={summaryYear}
          selectedMonth={summaryMonth}
          yearOptions={availableYears}
          monthOptions={monthOptions}
          error={summaryError}
          onYearChange={(event) => setSummaryYear(Number(event.target.value))}
          onMonthChange={(event) => setSummaryMonth(Number(event.target.value))}
        />

        {activeNav === "Settings" ? (
          <section id="section-settings">
            <CategoriesSettingsPage
              categories={categories}
              loading={categoryListLoading}
              error={categoryListError}
              onCreateCategory={handleCreateCategory}
              onUpdateCategory={handleUpdateCategory}
              onDeleteCategory={handleDeleteCategory}
              paydayDay={appSettings.payday_day}
              settingsError={settingsError}
              accountHolder={appSettings.account_holder}
              onSaveSettings={async (changes) => {
                await handleSaveSettings(changes);
                // Il nome sul conto cambia quali movimenti sono giroconti.
                if (changes.account_holder !== undefined) await handleSummaryLoad();
              }}
            />
          </section>
        ) : activeNav === "Pianificazione" ? (
          <section id="section-planning">
            <FinancialPlanningPage
              categories={categories}
              loading={categoryListLoading}
              error={categoryListError || planningPanelsError}
              year={summaryYear}
              month={summaryMonth}
              monthlyBudgets={monthlyBudgets}
              recurringExpenses={recurringExpenses}
              fixedVariableBreakdown={fixedVariableBreakdown}
              savingsObjectives={savingsObjectives}
              onSetCategoryBudget={handleSetCategoryBudget}
              onCreateObjective={handleCreateObjective}
              onDeleteObjective={handleDeleteObjective}
              onAddObjectiveContribution={handleAddObjectiveContribution}
              onSaveRecurringRule={async (payload) => {
                await handleSaveRecurringRule(payload);
                // Una ricorrenza confermata conta sempre come spesa.
                await handleSummaryLoad();
              }}
              onCreateBudgetCutPlan={handleCreateBudgetCutPlan}
              onApplyBudgetCutPlan={handleApplyBudgetCutPlan}
            />
          </section>
        ) : (
          <>
            {activeNav === "Dashboard" && (
              <section className="dashboard-glance" aria-label="Colpo d'occhio mese selezionato">
                <section className="narrative-dashboard" id="section-narrative">
                  <article className="payday-card" aria-label="Giorno di paga">
                    <div className="payday-copy">
                      <p className="payday-title">Giorno di Paga</p>
                      <strong className="payday-date">{formatPaydayDate(paydayInfo.payday)}</strong>
                      <div className="payday-dots" aria-hidden="true">
                        {paydayDots.map((_, index) => (
                          <span
                            key={index}
                            className={
                              index >= paydayInfo.todayDay - 1 &&
                              index < paydayInfo.todayDay - 1 + paydayInfo.daysRemaining
                                ? "active"
                                : ""
                            }
                          />
                        ))}
                      </div>
                    </div>
                    <div className="payday-ring" style={{ "--payday-progress": `${Math.max(8, Math.min(100, ((31 - paydayInfo.daysRemaining) / 31) * 100))}%` } as React.CSSProperties}>
                      <div>
                        <strong>{paydayInfo.daysRemaining}</strong>
                        <span>{paydayInfo.daysRemaining === 1 ? "GIORNO" : "GIORNI"}</span>
                      </div>
                    </div>
                  </article>

                  <article className="narrative-hero-card narrative-hero-card--month">
                    <p className="section-label">Questo mese</p>
                    <h2>{netResult >= 0 ? "Stai chiudendo in positivo" : "Mese da tenere d’occhio"}</h2>
                    <p>{narrativeTone}</p>
                    <div className="narrative-mini-grid">
                      <span><strong>{formatCurrency(netResult)}</strong> netto</span>
                      <span><strong>{formatCurrency(variableSpent)}</strong> variabili</span>
                      <span><strong>{formatCurrency(fixedExpected)}</strong> fissi/mese</span>
                    </div>
                  </article>

                  <article className="narrative-card narrative-card--fixed">
                    <div className="narrative-card__topline">
                      <span>Fissi del mese</span>
                      <strong>{formatCurrency(fixedExpected)}</strong>
                    </div>
                    <div className="progress-meter" aria-hidden>
                      <span style={{ width: `${Math.min(fixedExpected > 0 ? fixedPaid / fixedExpected : 0, 1) * 100}%` }} />
                    </div>
                    <p>{formatCurrency(fixedPaid)} già pagati · {formatCurrency(unpaidFixed)} ancora attesi.</p>
                  </article>

                  <article className="narrative-card narrative-card--budget">
                    <div className="narrative-card__topline">
                      <span>Budget caldi</span>
                      <strong>{narrativeBudgetRows.length || "—"}</strong>
                    </div>
                    {narrativeBudgetRows.length ? (
                      <ul className="narrative-list">
                        {narrativeBudgetRows.map((row) => (
                          <li key={row.category_id}>
                            <span>{row.label}</span>
                            <strong>{formatPercentage(row.completion, 0)}</strong>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p>Nessun budget critico.</p>
                    )}
                  </article>

                  <article className="narrative-card narrative-card--goal">
                    <div className="narrative-card__topline">
                      <span>Obiettivo</span>
                      <strong>{primaryObjective ? formatPercentage(objectiveProgress, 0) : "—"}</strong>
                    </div>
                    {primaryObjective ? (
                      <>
                        <p>{primaryObjective.name}</p>
                        <div className="progress-meter" aria-hidden>
                          <span style={{ width: `${objectiveProgress * 100}%` }} />
                        </div>
                        <small>Mancano {formatCurrency(primaryObjective.remaining_amount)}</small>
                      </>
                    ) : (
                      <p>Aggiungi un obiettivo in Pianificazione.</p>
                    )}
                    <button
                      type="button"
                      className="goal-add-button"
                      aria-label="Aggiungi obiettivo"
                      onClick={() => setShowObjectiveModal(true)}
                    >
                      +
                    </button>
                  </article>
                </section>

                <section className="highlight-row dashboard-top-grid">
                  {summaryData && (
                    <MonthlyNetCalendar
                      year={summaryYear}
                      month={summaryMonth}
                      dailyNet={dailyNet}
                      onPreviousMonth={handlePreviousMonth}
                      onNextMonth={handleNextMonth}
                      onSelectDate={handleCalendarDateSelect}
                    />
                  )}
                  {highlightCards.map((card) => (
                    <article key={card.label} className="card highlight-card">
                      <p className="highlight-card__label">{card.label}</p>
                      <p className="highlight-card__value">{card.value}</p>
                      <p className="highlight-card__helper">{card.helper}</p>
                    </article>
                  ))}
                </section>

                {excluded && (excluded.transfers_count > 0 || excluded.saved_total > 0) && (
                  <p className="summary-empty">
                    Non contati come spese:
                    {excluded.transfers_count > 0 &&
                      ` ${formatCurrency(excluded.transfers_total)} spostati fra i tuoi conti (${listOf([
                        ...excluded.transfers.map((item) => `${item.merchant}, ${shortDate(item.date)}`),
                        ...(moreTransfers > 0 ? [moreTransfers === 1 ? "un altro" : `altri ${moreTransfers}`] : []),
                      ])})`}
                    {excluded.transfers_count > 0 && excluded.saved_total > 0 && ";"}
                    {excluded.saved_total > 0 &&
                      ` ${formatCurrency(excluded.saved_total)} messi in Investimenti & Risparmio`}
                    .
                  </p>
                )}

                {planningPanelsError && (
                  <p className="form-error">Pannelli non caricati: {planningPanelsError}</p>
                )}
              </section>
            )}

            {activeNav === "Budget" && (
              <BudgetPage
                apiBaseUrl={API_BASE_URL}
                year={summaryYear}
                month={summaryMonth}
                incomeRows={incomeBudgetRows}
                expenseRows={expenseBudgetRows}
                selectedCategory={selectedCategory}
                merchants={categoryMerchants}
                merchantsLoading={categoryMerchantsLoading}
                merchantsError={categoryMerchantsError}
                onSelectCategory={handleBudgetRowClick}
                onOpenTransactions={(categoryId) => {
                  setTransactionsInitialCategoryId(categoryId);
                  handleBudgetRowClick(categoryId);
                  handleNavClick("Transactions");
                }}
              />
            )}
            {activeNav === "Analisi" && (
              <section id="section-analysis" className="page-section">
                <AnalysisPage
                  apiBaseUrl={API_BASE_URL}
                  year={summaryYear}
                  month={summaryMonth}
                  savingsObjectives={savingsObjectives}
                  onOpenUploadDialog={handleOpenUploadDialog}
                  onOpenCategory={(categoryId) => {
                    setTransactionsInitialCategoryId(categoryId);
                    handleBudgetRowClick(categoryId);
                    handleNavClick("Transactions");
                  }}
                />
              </section>
            )}

            {activeNav === "Transactions" && (
              <TransactionsPage
                apiBaseUrl={API_BASE_URL}
                year={summaryYear}
                month={summaryMonth}
                categories={categories}
                initialCategoryId={transactionsInitialCategoryId}
                onInitialCategoryConsumed={() => setTransactionsInitialCategoryId(null)}
                onCategoryContextChange={handleBudgetRowClick}
                categoryMerchants={categoryMerchants}
                categoryMerchantsLoading={categoryMerchantsLoading}
                categoryMerchantsError={categoryMerchantsError}
                reassignSelections={reassignSelections}
                reassignError={reassignError}
                reassigningMerchant={reassigningMerchant}
                onReassignSelectionChange={handleReassignSelectionChange}
                onReassign={handleReassign}
                importData={data}
                resolveAssetUrl={resolveApiAssetUrl}
                onRefreshAfterMutation={async () => {
                  await refreshSummaryData();
                }}
              />
            )}
          </>
        )}
      </main>
    </div>
  );
};

export default App;
