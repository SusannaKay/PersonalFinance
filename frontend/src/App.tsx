import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import "./App.css";
import InfoIcon from "./components/InfoIcon";
import DashboardHeader from "./components/dashboard/DashboardHeader";
import HeroMonthlySummaryCard from "./components/dashboard/HeroMonthlySummaryCard";
import CategoriesOverview from "./components/dashboard/CategoriesOverview";
import TopMerchantsCard from "./components/dashboard/TopMerchantsCard";
import InsightsPanel from "./components/dashboard/InsightsPanel";
import BottomPanel from "./components/dashboard/BottomPanel";
import QuickActionsPanel from "./components/dashboard/QuickActionsPanel";
import {
  bulkUpdateTransactionCategory,
  createCategory,
  deleteCategory,
  fetchCategories,
  fetchSyncStatus,
  runSync,
  updateCategory,
} from "./api";
import type { CategoryInfo, SyncStatus } from "./api";
import { CategoriesSettingsPage } from "./components/settings/CategoriesSettingsPage";
import { formatCurrency, formatPercentage, MONTH_LABELS } from "./utils/formatting";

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

type MonthlyCategorySummary = {
  category_id: string;
  label: string;
  amount_sum: number;
};

type TagSummary = {
  tag: string;
  amount_sum: number;
};

type TopMerchant = {
  merchant_clean: string;
  total_spent: number;
  transactions_count: number;
};

type CategoryMerchant = {
  merchant_clean: string;
  amount_sum: number;
  transactions_count: number;
  merchant_raw_samples: string[];
};

type CategoryTransaction = {
  id: number;
  date: string;
  merchant_clean: string;
  merchant_raw: string;
  amount: number;
  tags?: string[];
};

type CategoryMerchantsResponse = {
  category_id: string;
  category_label: string;
  merchants: CategoryMerchant[];
};

type DailyExpense = {
  date: string;
  amount: number;
};

type CategoryTransactionsResponse = {
  category_id: string;
  category_label: string;
  transactions: CategoryTransaction[];
};

type MonthlySummary = {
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
};

type ZeroSpendGoal = {
  year: number;
  month: number;
  zero_spend_days_target: number | null;
};

type BudgetRow = {
  category_id: string;
  label: string;
  actual: number;
  budget: number;
  difference: number;
  completion: number;
  type: "income" | "expense";
};

const API_BASE_URL = "http://localhost:8001";
const CLEAN_API_URL = `${API_BASE_URL}/clean`;

const resolveApiAssetUrl = (path: string) => {
  if (path.startsWith("http://") || path.startsWith("https://")) {
    return path;
  }
  return `${API_BASE_URL}${path}`;
};

const NAV_ITEMS = ["Dashboard", "Budget", "Transactions", "Insight", "Settings"];

const SECTION_ANCHORS: Record<string, string> = {
  Dashboard: "section-dashboard",
  Budget: "section-budget",
  Transactions: "section-transactions",
  Insight: "section-behavior-insights",
  Settings: "section-settings",
};

  const CATEGORY_BUDGETS: Record<string, number> = {
  housing: 1200,
  groceries: 480,
  health: 200,
  transport: 250,
  car: 320,
  tabacchi: 120,
  shopping: 350,
  pets: 120,
  subscriptions: 90,
  entertainment: 220,
  travel: 500,
  work: 180,
  investments: 800,
};

const CATEGORY_BUDGETS_STORAGE_KEY = "personal-finance-category-budgets";

const CATEGORY_COLORS: Record<string, string> = {
  housing: "#34d399",
  groceries: "#10b981",
  health: "#6ee7b7",
  transport: "#22d3ee",
  car: "#38bdf8",
  tabacchi: "#a855f7",
  shopping: "#f472b6",
  pets: "#fb7185",
  subscriptions: "#f97316",
  entertainment: "#facc15",
  travel: "#ef4444",
  work: "#60a5fa",
  investments: "#2563eb",
  unknown: "#94a3b8",
};

const BASE_NET_WORTH = 240_000;

const monthOptions = MONTH_LABELS;

const buildBudgetRows = (
  entries: MonthlyCategorySummary[],
  type: "income" | "expense",
  budgetOverrides: Record<string, number>
): BudgetRow[] => {
  const fallback = type === "income" ? 2_000 : 400;
  return entries
    .map((entry) => {
      const actual = Math.abs(entry.amount_sum);
      const budget =
        budgetOverrides[entry.category_id] ??
        CATEGORY_BUDGETS[entry.category_id] ??
        fallback;
      const difference =
        type === "income" ? actual - budget : budget - actual;
      const completion = budget === 0 ? 0 : actual / budget;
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
  const [files, setFiles] = useState<File[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<CleanResponse | null>(null);
  const [syncStatus, setSyncStatus] = useState<SyncStatus | null>(null);
  const [syncLoading, setSyncLoading] = useState(false);
  const [syncError, setSyncError] = useState<string | null>(null);
  const [showUploadModal, setShowUploadModal] = useState(false);

  const now = new Date();
  const [summaryYear, setSummaryYear] = useState(now.getFullYear());
  const [summaryMonth, setSummaryMonth] = useState(now.getMonth() + 1);
  const [summaryLoading, setSummaryLoading] = useState(false);
  const [summaryError, setSummaryError] = useState<string | null>(null);
  const [summaryData, setSummaryData] = useState<MonthlySummary | null>(null);
  const [categories, setCategories] = useState<CategoryInfo[]>([]);
  const [categoryListError, setCategoryListError] = useState<string | null>(null);
  const [categoryBudgets, setCategoryBudgets] = useState<Record<string, number>>(() => {
    if (typeof window === "undefined") {
      return {};
    }
    try {
      const stored = window.localStorage.getItem(CATEGORY_BUDGETS_STORAGE_KEY);
      return stored ? (JSON.parse(stored) as Record<string, number>) : {};
    } catch {
      return {};
    }
  });
  const [categoryListLoading, setCategoryListLoading] = useState(false);
  const [selectedCategory, setSelectedCategory] = useState<MonthlyCategorySummary | null>(
    null
  );
  const [categoryMerchants, setCategoryMerchants] = useState<CategoryMerchant[]>([]);
  const [categoryMerchantsLoading, setCategoryMerchantsLoading] = useState(false);
  const [categoryMerchantsError, setCategoryMerchantsError] = useState<string | null>(null);
  const [categoryTransactions, setCategoryTransactions] = useState<CategoryTransaction[]>([]);
  const [categoryTransactionsLoading, setCategoryTransactionsLoading] = useState(false);
  const [categoryTransactionsError, setCategoryTransactionsError] = useState<string | null>(
    null
  );
  const [reassignSelections, setReassignSelections] = useState<Record<string, string>>({});
  const [reassigningMerchant, setReassigningMerchant] = useState<string | null>(null);
  const [reassignError, setReassignError] = useState<string | null>(null);
  const [showMerchantRaw, setShowMerchantRaw] = useState(false);
  const [deletingTransactionId, setDeletingTransactionId] = useState<number | null>(null);
  const [activeNav, setActiveNav] = useState("Dashboard");
  const [trendType, setTrendType] = useState<"income" | "expense">("expense");
  const [selectedTransactionIds, setSelectedTransactionIds] = useState<number[]>([]);
  const [bulkCategoryId, setBulkCategoryId] = useState("");
  const [bulkUpdating, setBulkUpdating] = useState(false);
  const [bulkError, setBulkError] = useState<string | null>(null);
  const [zeroSpendTarget, setZeroSpendTarget] = useState<number | null>(null);
  const detailRef = useRef<HTMLDivElement | null>(null);
  const [allTransactionsMode, setAllTransactionsMode] = useState(false);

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

      const response = await fetch(CLEAN_API_URL, {
        method: "POST",
        body: formData,
      });

      if (!response.ok) {
        const payload = await response
          .json()
          .catch(() => ({ detail: "Errore sconosciuto" }));
        throw new Error(payload.detail || "Impossibile pulire i file.");
      }

      const json: CleanResponse = await response.json();
      setData(json);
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

  const fetchMonthlySummary = useCallback(async (): Promise<MonthlySummary> => {
    const response = await fetch(
      `${API_BASE_URL}/summary/monthly?year=${summaryYear}&month=${summaryMonth}`
    );
    if (!response.ok) {
      const payload = await response.json().catch(() => ({ detail: "Errore" }));
      throw new Error(payload.detail || "Impossibile caricare il riepilogo");
    }
    return (await response.json()) as MonthlySummary;
  }, [summaryMonth, summaryYear]);

  const fetchZeroSpendGoal = useCallback(async (): Promise<number | null> => {
    const response = await fetch(
      `${API_BASE_URL}/behavior/goals/zero-spend?year=${summaryYear}&month=${summaryMonth}`
    );
    if (!response.ok) {
      return null;
    }
    const payload = (await response.json()) as ZeroSpendGoal;
    const value = payload?.zero_spend_days_target;
    return typeof value === "number" ? value : null;
  }, [summaryMonth, summaryYear]);

  const refreshSummaryData = useCallback(async () => {
    const [summary, goal] = await Promise.all([
      fetchMonthlySummary(),
      fetchZeroSpendGoal().catch(() => null),
    ]);
    setSummaryData(summary);
    setZeroSpendTarget(goal);
    return summary;
  }, [fetchMonthlySummary, fetchZeroSpendGoal]);

  const refreshCategories = useCallback(async () => {
    setCategoryListLoading(true);
    try {
      const payload = await fetchCategories(API_BASE_URL);
      setCategories(payload);
      setCategoryListError(null);
      return payload;
    } catch (err) {
      const message =
        (err as Error).message || "Impossibile caricare le categorie";
      setCategoryListError(message);
      throw err;
    } finally {
      setCategoryListLoading(false);
    }
  }, [API_BASE_URL]);

  const handleSetCategoryBudget = useCallback((categoryId: string, budget: number | null) => {
    setCategoryBudgets((prev) => {
      const next = { ...prev };
      if (budget === null) {
        delete next[categoryId];
      } else {
        next[categoryId] = budget;
      }
      return next;
    });
  }, []);

  const handleCreateCategory = useCallback(
    async (label: string) => {
      setCategoryListError(null);
      try {
        await createCategory(API_BASE_URL, label);
        await refreshCategories();
      } catch (err) {
        const message =
          (err as Error).message || "Impossibile creare la categoria";
        setCategoryListError(message);
        throw err;
      }
    },
    [API_BASE_URL, refreshCategories]
  );

  const handleUpdateCategory = useCallback(
    async (categoryId: string, label: string) => {
      setCategoryListError(null);
      try {
        await updateCategory(API_BASE_URL, categoryId, label);
        await refreshCategories();
      } catch (err) {
        const message =
          (err as Error).message || "Impossibile aggiornare la categoria";
        setCategoryListError(message);
        throw err;
      }
    },
    [API_BASE_URL, refreshCategories]
  );

  const handleDeleteCategory = useCallback(
    async (categoryId: string) => {
      setCategoryListError(null);
      try {
        await deleteCategory(API_BASE_URL, categoryId);
        await refreshCategories();
      } catch (err) {
        const message =
          (err as Error).message || "Impossibile eliminare la categoria";
        setCategoryListError(message);
        throw err;
      }
    },
    [API_BASE_URL, refreshCategories]
  );

  const handleSummaryLoad = useCallback(async () => {
    setSummaryError(null);
    setSummaryLoading(true);
    setZeroSpendTarget(null);
    setSelectedCategory(null);
    setCategoryMerchants([]);
    setCategoryMerchantsError(null);
    setCategoryTransactions([]);
    setCategoryTransactionsError(null);
    try {
      await refreshSummaryData();
    } catch (err) {
      setSummaryError((err as Error).message);
      setSummaryData(null);
      setZeroSpendTarget(null);
    } finally {
      setSummaryLoading(false);
    }
  }, [refreshSummaryData]);

  const refreshSyncStatus = useCallback(async () => {
    setSyncError(null);
    try {
      const status = await fetchSyncStatus(API_BASE_URL);
      setSyncStatus(status);
    } catch (err) {
      setSyncError((err as Error).message);
    }
  }, []);

  const handleRunSync = useCallback(async () => {
    setSyncLoading(true);
    setSyncError(null);
    setSyncStatus((prev) => ({
      last_sync_ts: prev?.last_sync_ts ?? null,
      last_sync_status: "running",
      last_sync_message: "Sync in corso...",
    }));
    try {
      await runSync(API_BASE_URL);
    } catch (err) {
      setSyncError((err as Error).message);
    } finally {
      setSyncLoading(false);
      window.setTimeout(() => {
        void refreshSyncStatus();
      }, 1200);
    }
  }, [refreshSyncStatus]);

  const fetchCategoryMerchantsData = useCallback(
    async (categoryId: string) => {
      const response = await fetch(
        `${API_BASE_URL}/summary/monthly/category-merchants?year=${summaryYear}&month=${summaryMonth}&category_id=${categoryId}`
      );
      if (!response.ok) {
        const payload = await response.json().catch(() => ({ detail: "Errore" }));
        throw new Error(
          payload.detail || "Impossibile caricare i merchant della categoria"
        );
      }
      return (await response.json()) as CategoryMerchantsResponse;
    },
    [summaryMonth, summaryYear]
  );

  const fetchCategoryTransactionsData = useCallback(
    async (categoryId: string) => {
      const response = await fetch(
        `${API_BASE_URL}/summary/monthly/category-transactions?year=${summaryYear}&month=${summaryMonth}&category_id=${categoryId}`
      );
      if (!response.ok) {
        const payload = await response.json().catch(() => ({ detail: "Errore" }));
        throw new Error(
          payload.detail || "Impossibile caricare le transazioni della categoria"
        );
      }
      return (await response.json()) as CategoryTransactionsResponse;
    },
    [summaryMonth, summaryYear]
  );

  const loadCategoryMerchants = useCallback(
    async (categoryId: string) => {
      setCategoryMerchantsError(null);
      setCategoryMerchants([]);
      setCategoryMerchantsLoading(true);
      try {
        const result = await fetchCategoryMerchantsData(categoryId);
        setCategoryMerchants(result.merchants);
      } catch (err) {
        setCategoryMerchantsError((err as Error).message);
      } finally {
        setCategoryMerchantsLoading(false);
      }
    },
    [fetchCategoryMerchantsData]
  );

  const loadCategoryTransactions = useCallback(
    async (categoryId: string) => {
      setAllTransactionsMode(false);
      setCategoryTransactionsError(null);
      setCategoryTransactions([]);
      setCategoryTransactionsLoading(true);
      try {
        const result = await fetchCategoryTransactionsData(categoryId);
        setCategoryTransactions(result.transactions);
      } catch (err) {
        setCategoryTransactionsError((err as Error).message);
      } finally {
        setCategoryTransactionsLoading(false);
      }
    },
    [fetchCategoryTransactionsData]
  );

  const loadAllMonthlyTransactions = useCallback(async () => {
    setSelectedCategory(null);
    setAllTransactionsMode(true);
    setShowMerchantRaw(false);
    setCategoryTransactionsError(null);
    setCategoryTransactions([]);
    setCategoryTransactionsLoading(true);
    try {
      if (!summaryData) {
        throw new Error("Nessun riepilogo disponibile per le transazioni del mese.");
      }
      const categoriesToFetch = summaryData.by_category.map((item) => item.category_id);
      const results = await Promise.all(
        categoriesToFetch.map((categoryId) => fetchCategoryTransactionsData(categoryId))
      );
      const combined = results.flatMap((res) => res.transactions);
      combined.sort((a, b) => new Date(a.date).getTime() - new Date(b.date).getTime());
      setCategoryTransactions(combined);
    } catch (err) {
      setCategoryTransactionsError((err as Error).message);
    } finally {
      setCategoryTransactionsLoading(false);
    }
  }, [fetchCategoryTransactionsData, summaryData]);

  const handleCategorySelect = useCallback(
    (category: MonthlyCategorySummary) => {
      setSelectedCategory(category);
      setShowMerchantRaw(false);
      void loadCategoryMerchants(category.category_id);
      void loadCategoryTransactions(category.category_id);
    },
    [loadCategoryMerchants, loadCategoryTransactions]
  );

  const handleReassignSelectionChange = (merchant: string, categoryId: string) => {
    setReassignSelections((prev) => ({ ...prev, [merchant]: categoryId }));
  };

  const handleReassign = async (merchant: string) => {
    const nextCategory = reassignSelections[merchant];
    if (!nextCategory) {
      return;
    }
    setReassignError(null);
    setReassigningMerchant(merchant);
    try {
      const response = await fetch(`${API_BASE_URL}/merchants/reassign`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          merchant_clean: merchant,
          category_id: nextCategory,
        }),
      });
      if (!response.ok) {
        const payload = await response.json().catch(() => ({ detail: "Errore" }));
        throw new Error(payload.detail || "Impossibile riassegnare il merchant");
      }
      setCategoryMerchants((prev) =>
        prev.filter((merchantRow) => merchantRow.merchant_clean !== merchant)
      );
      setCategoryTransactions((prev) =>
        prev.filter((transaction) => transaction.merchant_clean !== merchant)
      );
      setReassignSelections((prev) => {
        const next = { ...prev };
        delete next[merchant];
        return next;
      });
      await Promise.all([
        selectedCategory ? loadCategoryMerchants(selectedCategory.category_id) : Promise.resolve(),
        selectedCategory
          ? loadCategoryTransactions(selectedCategory.category_id)
          : Promise.resolve(),
        refreshSummaryData(),
      ]);
    } catch (err) {
      setReassignError((err as Error).message);
    } finally {
      setReassigningMerchant(null);
    }
  };

  const handleDeleteTransaction = async (transactionId: number) => {
    if (!selectedCategory) return;
    setCategoryTransactionsError(null);
    setDeletingTransactionId(transactionId);
    try {
      const response = await fetch(`${API_BASE_URL}/transactions/${transactionId}`, {
        method: "DELETE",
      });
      if (!response.ok) {
        const payload = await response.json().catch(() => ({ detail: "Errore" }));
        throw new Error(payload.detail || "Impossibile eliminare la transazione");
      }
      await Promise.all([
        loadCategoryTransactions(selectedCategory.category_id),
        refreshSummaryData(),
      ]);
    } catch (err) {
      setCategoryTransactionsError((err as Error).message);
    } finally {
      setDeletingTransactionId(null);
    }
  };

  const toggleTransactionSelection = (transactionId: number, selected: boolean) => {
    setSelectedTransactionIds((prev) => {
      const next = new Set(prev);
      if (selected) {
        next.add(transactionId);
      } else {
        next.delete(transactionId);
      }
      return Array.from(next);
    });
  };

  const handleSelectAllTransactions = (selected: boolean) => {
    if (!categoryTransactions.length) {
      setSelectedTransactionIds([]);
      return;
    }
    if (selected) {
      setSelectedTransactionIds(categoryTransactions.map((tx) => tx.id));
    } else {
      setSelectedTransactionIds([]);
    }
  };

  const clearTransactionSelection = () => {
    setSelectedTransactionIds([]);
    setBulkCategoryId("");
    setBulkError(null);
  };

  const handleBulkCategoryUpdate = async () => {
    if (!selectedCategory) return;
    if (!bulkCategoryId || !selectedTransactionIds.length) {
      setBulkError("Seleziona almeno una transazione e una categoria.");
      return;
    }
    setBulkUpdating(true);
    setBulkError(null);
    try {
      await bulkUpdateTransactionCategory(API_BASE_URL, selectedTransactionIds, bulkCategoryId);
      clearTransactionSelection();
      await Promise.all([
        loadCategoryTransactions(selectedCategory.category_id),
        loadCategoryMerchants(selectedCategory.category_id),
        refreshSummaryData(),
      ]);
    } catch (err) {
      setBulkError((err as Error).message);
    } finally {
      setBulkUpdating(false);
    }
  };

  useEffect(() => {
    void handleSummaryLoad();
  }, [handleSummaryLoad]);

  useEffect(() => {
    void refreshCategories();
  }, [refreshCategories]);

  useEffect(() => {
    void refreshSyncStatus();
    void handleRunSync();
  }, [refreshSyncStatus, handleRunSync]);

  useEffect(() => {
    if (typeof window === "undefined") {
      return;
    }
    window.localStorage.setItem(
      CATEGORY_BUDGETS_STORAGE_KEY,
      JSON.stringify(categoryBudgets)
    );
  }, [categoryBudgets]);

  useEffect(() => {
    if (selectedCategory && detailRef.current) {
      detailRef.current.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }, [selectedCategory]);

  useEffect(() => {
    setSelectedTransactionIds((prev) =>
      prev.filter((txId) => categoryTransactions.some((tx) => tx.id === txId))
    );
  }, [categoryTransactions]);

  useEffect(() => {
    setSelectedTransactionIds([]);
    setBulkCategoryId("");
    setBulkError(null);
  }, [selectedCategory?.category_id]);

  const monthName = useMemo(
    () =>
      new Date(summaryYear, summaryMonth - 1).toLocaleString("it-IT", {
        month: "long",
      }),
    [summaryMonth, summaryYear]
  );

  const syncStatusLabel = useMemo(() => {
    if (!syncStatus?.last_sync_ts) {
      return "Mai";
    }
    const parsed = new Date(syncStatus.last_sync_ts);
    if (Number.isNaN(parsed.getTime())) {
      return syncStatus.last_sync_ts;
    }
    return parsed.toLocaleString("it-IT");
  }, [syncStatus]);

  const incomeBudgetRows = useMemo(() => {
    if (!summaryData) return [] as BudgetRow[];
    const entries = summaryData.by_category.filter((item) => item.amount_sum > 0);
    return buildBudgetRows(entries, "income", categoryBudgets);
  }, [summaryData, categoryBudgets]);

  const expenseBudgetRows = useMemo(() => {
    if (!summaryData) return [] as BudgetRow[];
    const entries = summaryData.by_category.filter((item) => item.amount_sum < 0);
    return buildBudgetRows(entries, "expense", categoryBudgets);
  }, [summaryData, categoryBudgets]);

  const totalIncome = summaryData?.total_income ?? 0;
  const totalExpenses = Math.abs(summaryData?.total_expenses ?? 0);
  const netResult = summaryData?.net ?? 0;
  const totalSavings = Math.max(netResult, 0);
  const dailyExpenses = summaryData?.daily_expenses ?? [];

  const totalIncomeBudget = incomeBudgetRows.reduce((sum, row) => sum + row.budget, 0);
  const totalExpenseBudget = expenseBudgetRows.reduce((sum, row) => sum + row.budget, 0);


  const topMerchants = summaryData?.top_merchants ?? [];
  const overviewMerchants = useMemo(
    () =>
      topMerchants.map((merchant) => ({
        name: merchant.merchant_clean || "—",
        totalAmount: Math.abs(merchant.total_spent),
        transactionCount: merchant.transactions_count,
      })),
    [topMerchants]
  );
  const categoryBreakdownRows = summaryData?.by_category ?? [];
  const expenseCategoryVolume = useMemo(
    () =>
      categoryBreakdownRows.reduce(
        (sum, row) => sum + (row.amount_sum < 0 ? Math.abs(row.amount_sum) : 0),
        0
      ),
    [categoryBreakdownRows]
  );
  const expenseCategoryHighlights = useMemo(
    () =>
      categoryBreakdownRows
        .filter((row) => row.amount_sum < 0)
        .map((row) => {
          const actual = Math.abs(row.amount_sum);
          const budgetRow = expenseBudgetRows.find(
            (budget) => budget.category_id === row.category_id
          );
          return {
            id: row.category_id,
            name: row.label,
            typeLabel: "Spese",
            total: actual,
            share: expenseCategoryVolume > 0 ? actual / expenseCategoryVolume : 0,
            budget: budgetRow?.budget,
          };
        })
        .sort((a, b) => b.total - a.total)
        .slice(0, 3),
    [categoryBreakdownRows, expenseBudgetRows, expenseCategoryVolume]
  );
  const selectedTransactionSet = useMemo(
    () => new Set(selectedTransactionIds),
    [selectedTransactionIds]
  );

  const unallocatedAmount = summaryData?.by_category.find(
    (row) => row.category_id === "unknown"
  )?.amount_sum;

  const daysInMonth = new Date(summaryYear, summaryMonth, 0).getDate();
  const today = new Date();
  const daysElapsed =
    today.getFullYear() === summaryYear && today.getMonth() + 1 === summaryMonth
      ? today.getDate()
      : daysInMonth;
  const periodCompletion = daysInMonth ? daysElapsed / daysInMonth : 0;
  const savingsRate = totalIncome === 0 ? 0 : Math.max(0, (totalIncome + (summaryData?.total_expenses ?? 0)) / totalIncome);
  const burnRate = totalIncome === 0 ? 0 : totalExpenses / totalIncome;
  const spendingDays = summaryData?.spending_days ?? 0;
  const zeroSpendDays = summaryData?.zero_spend_days ?? 0;
  const estimatedSaved = summaryData?.estimated_zero_spend_saving ?? 0;
  const reachedTarget =
    zeroSpendTarget != null && zeroSpendDays >= zeroSpendTarget;

  const highlightCards = [
    {
      label: "Selected period",
      value: `${monthName} ${summaryYear}`,
      helper: `Periodo completato ${formatPercentage(periodCompletion)}`,
    },
    {
      label: "Income vs Expense",
      value: `${formatCurrency(totalIncome)} / ${formatCurrency(totalExpenses)}`,
      helper: `Burn rate ${formatPercentage(burnRate)}`,
    },
    {
      label: "Savings rate",
      value: formatPercentage(savingsRate),
      helper: `${formatCurrency(totalSavings)} accantonati`,
    },
    {
      label: "Zero-spent days",
      value:
        zeroSpendTarget != null
          ? `${zeroSpendDays} / ${zeroSpendTarget}`
          : `${zeroSpendDays}`,
      helper:
        zeroSpendDays > 0 && estimatedSaved > 0
          ? `Risparmio stimato: ${formatCurrency(estimatedSaved)}`
          : "Carica il mese per vedere i giorni senza spesa",
      status: reachedTarget ? "success" : "default",
    },
  ];

  const trendRows = trendType === "income" ? incomeBudgetRows : expenseBudgetRows;
  const trendTitle = trendType === "income" ? "Income focus" : "Expense focus";

  const chartLegendForRow = (row: BudgetRow) =>
    CATEGORY_COLORS[row.category_id] ?? "#cbd5f5";

  const totalNetWorth = BASE_NET_WORTH + (summaryData?.net ?? 0);

  const handleBudgetRowClick = (categoryId: string) => {
    if (!summaryData) return;
    const target = summaryData.by_category.find((item) => item.category_id === categoryId);
    if (target) {
      handleCategorySelect(target);
    }
  };

  const trendMax = trendRows.reduce((max, row) => Math.max(max, row.actual), 0);

  const transactionsHelperMessage = allTransactionsMode
    ? `Mostrate ${categoryTransactions.length} transazioni del mese`
    : selectedCategory
    ? `Mostrati ${categoryTransactions.length} movimenti in ${selectedCategory.label}`
    : "Seleziona una categoria dalle tabelle budget";

  const handleViewAllTransactions = async () => {
    await loadAllMonthlyTransactions();
    handleNavClick("Transactions");
  };

  return (
    <div className="app-shell">
      <header className="nav-bar">
        <div className="brand">
          <div className="logo-dot" />
          <div>
            <p className="brand-title">Personal Finance HQ</p>
            <p className="brand-subtitle">Ben tornata, Amy!</p>
          </div>
        </div>
        <nav className="nav-tabs">
          {NAV_ITEMS.map((item) => (
            <button
              key={item}
              className={`nav-tab${activeNav === item ? " active" : ""}`}
              type="button"
              onClick={() => handleNavClick(item)}
            >
              {item}
            </button>
          ))}
        </nav>
        <div className="nav-actions">
          <div className="pill success">
            {unallocatedAmount && Math.abs(unallocatedAmount) > 0
              ? `${formatCurrency(Math.abs(unallocatedAmount))} unallocated`
              : "0 unallocated items"}
          </div>
          <div className="avatar">A</div>
        </div>
      </header>

      {showUploadModal && (
        <div
          className="modal-overlay"
          style={{
            position: "fixed",
            inset: 0,
            background: "rgba(0,0,0,0.4)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            zIndex: 20,
          }}
        >
          <div
            className="card"
            style={{
              width: "min(700px, 90vw)",
              maxHeight: "90vh",
              overflowY: "auto",
              background: "#fff",
              padding: "20px",
            }}
          >
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                marginBottom: "12px",
              }}
            >
              <h3 style={{ margin: 0 }}>Carica estratti</h3>
              <button type="button" className="ghost-button" onClick={handleCloseUploadDialog}>
                Chiudi
              </button>
            </div>
            <QuickActionsPanel
              handleFileChange={handleFileChange}
              handleSubmit={handleSubmit}
              files={files}
              loading={loading}
              error={error}
              data={
                data
                  ? {
                      total_transactions: data.total_transactions,
                      readable_ratio: data.readable_ratio,
                    }
                  : null
              }
              onOpenTransactionsFeed={() => handleNavClick("Transactions")}
              onNavigateToSettings={() => setActiveNav("Settings")}
            />
          </div>
        </div>
      )}

      <main className="dashboard">
        <DashboardHeader
          selectedYear={summaryYear}
          selectedMonth={summaryMonth}
          monthOptions={monthOptions}
          isLoading={summaryLoading}
          error={summaryError}
          syncLoading={syncLoading}
          syncStatus={syncStatusLabel}
          syncMessage={syncStatus?.last_sync_message ?? null}
          syncError={syncError}
          onYearChange={(event) => setSummaryYear(Number(event.target.value))}
          onMonthChange={(event) => setSummaryMonth(Number(event.target.value))}
          onReload={() => void handleSummaryLoad()}
          onSync={() => void handleRunSync()}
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
              onLoadCategories={refreshCategories}
              categoryBudgets={categoryBudgets}
              onSetCategoryBudget={handleSetCategoryBudget}
            />
          </section>
        ) : (
          <>
            <section className="highlight-row">
              {highlightCards.map((card) => {
                const statusClass =
                  card.status === "success" ? " highlight-card--success" : "";
                return (
                  <article
                    key={card.label}
                    className={`card highlight-card${statusClass}`}
                  >
                  <p className="highlight-card__label">{card.label}</p>
                  <p className="highlight-card__value">{card.value}</p>
                  <p className="highlight-card__helper">{card.helper}</p>
                  </article>
                );
              })}
            </section>

            <div className="dashboard-columns">
              <div className="dashboard-column dashboard-column--primary">
                {summaryData ? (
                  <>
                    <HeroMonthlySummaryCard
                      periodLabel={`${monthName} ${summaryYear}`}
                      totalIncome={totalIncome}
                      incomeBudget={totalIncomeBudget}
                      totalExpenses={totalExpenses}
                      expenseBudget={totalExpenseBudget}
                      netAmount={netResult}
                      totalNetWorth={totalNetWorth}
                      dailyExpenses={dailyExpenses}
                      onViewTransactions={handleViewAllTransactions}
                    />
                    <CategoriesOverview
                      categories={expenseCategoryHighlights}
                      onViewAllCategories={() => handleNavClick("Budget")}
                      onCategoryClick={handleBudgetRowClick}
                    />
                    <section id="section-trends" className="trend-transactions">
                      <article className="card trend-panel">
                        <header>
                          <div>
                            <p className="section-label">Trends</p>
                            <h3>{trendTitle}</h3>
                          </div>
                          <div className="trend-toggle">
                            <button
                              type="button"
                              className={trendType === "income" ? "active" : ""}
                              onClick={() => setTrendType("income")}
                            >
                              Income
                            </button>
                            <button
                              type="button"
                              className={trendType === "expense" ? "active" : ""}
                              onClick={() => setTrendType("expense")}
                            >
                              Expenses
                            </button>
                          </div>
                        </header>
                        {trendRows.length ? (
                          <ul className="trend-list">
                            {trendRows.slice(0, 6).map((row) => (
                              <li
                                key={row.category_id}
                                role="button"
                                onClick={() => handleBudgetRowClick(row.category_id)}
                                tabIndex={0}
                              >
                                <div className="trend-row">
                                  <span>{row.label}</span>
                                  <span>{formatCurrency(row.actual)}</span>
                                </div>
                                <div className="trend-bar">
                                  <div
                                    className="trend-value"
                                    style={{
                                      width: `${trendMax ? (row.actual / trendMax) * 100 : 0}%`,
                                      backgroundColor: chartLegendForRow(row),
                                    }}
                                  />
                                </div>
                              </li>
                            ))}
                          </ul>
                        ) : (
                          <p>Nessun trend per il tipo selezionato.</p>
                        )}
                      </article>
                    </section>
                    <TopMerchantsCard
                      merchants={overviewMerchants}
                      onOpenTransactions={() => handleNavClick("Transactions")}
                    />
                  </>
                ) : (
                  <p className="summary-empty">Carica un riepilogo per mostrare le metriche mensili.</p>
                )}

                <section id="section-budget" className="budget-grid">
                  <article className="card budget-table">
                    <header>
                      <div>
                        <p className="section-label">Budget</p>
                        <h2>Entrate</h2>
                      </div>
                      <span>{incomeBudgetRows.length} categorie</span>
                    </header>
                    {summaryData ? (
                      <table>
                        <thead>
                          <tr>
                          <th>Categoria</th>
                          <th>Budget</th>
                          <th>Actual</th>
                          <th>Difference</th>
                        </tr>
                      </thead>
                      <tbody>
                        {incomeBudgetRows.map((row) => (
                          <tr
                              key={row.category_id}
                              className={
                                selectedCategory?.category_id === row.category_id ? "selected" : ""
                              }
                              onClick={() => handleBudgetRowClick(row.category_id)}
                            >
                              <td>{row.label}</td>
                              <td>{formatCurrency(row.budget)}</td>
                              <td>{formatCurrency(row.actual)}</td>
                              <td className={row.difference < 0 ? "negative" : "positive"}>
                                {formatCurrency(row.difference)}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    ) : (
                      <p>Carica un riepilogo per vedere i dati.</p>
                    )}
                  </article>

                  <article className="card budget-table">
                    <header>
                      <div>
                        <p className="section-label">Budget</p>
                        <h2>Spese</h2>
                      </div>
                      <span>{expenseBudgetRows.length} categorie</span>
                    </header>
                    {summaryData ? (
                      <table>
                        <thead>
                          <tr>
                          <th>Categoria</th>
                          <th>Budget</th>
                          <th>Actual</th>
                          <th>Difference</th>
                        </tr>
                      </thead>
                      <tbody>
                        {expenseBudgetRows.map((row) => (
                          <tr
                              key={row.category_id}
                              className={
                                selectedCategory?.category_id === row.category_id ? "selected" : ""
                              }
                              onClick={() => handleBudgetRowClick(row.category_id)}
                            >
                              <td>{row.label}</td>
                              <td>{formatCurrency(row.budget)}</td>
                              <td>{formatCurrency(row.actual)}</td>
                              <td className={row.difference < 0 ? "negative" : "positive"}>
                                {formatCurrency(row.difference)}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    ) : (
                      <p>Carica un riepilogo per vedere i dati.</p>
                    )}
                  </article>
                </section>

              </div>

              <section id="section-behavior-insights">
                <InsightsPanel
                  apiBaseUrl={API_BASE_URL}
                  year={summaryYear}
                  month={summaryMonth}
                  onOpenUploadDialog={handleOpenUploadDialog}
                />
              </section>
            </div>

            <section id="section-transactions">
              <BottomPanel
                apiBaseUrl={API_BASE_URL}
                trendTitle={trendTitle}
                trendRows={trendRows}
                trendType={trendType}
                setTrendType={setTrendType}
                trendMax={trendMax}
                chartLegendForRow={chartLegendForRow}
                transactionsHelperMessage={transactionsHelperMessage}
                showMerchantRaw={showMerchantRaw}
                setShowMerchantRaw={setShowMerchantRaw}
                categoryTransactionsError={categoryTransactionsError}
                categoryTransactionsLoading={categoryTransactionsLoading}
                categoryTransactions={categoryTransactions}
                handleDeleteTransaction={handleDeleteTransaction}
                selectedTransactionIds={selectedTransactionIds}
                selectedTransactionSet={selectedTransactionSet}
                handleSelectAllTransactions={handleSelectAllTransactions}
                toggleTransactionSelection={toggleTransactionSelection}
                clearTransactionSelection={clearTransactionSelection}
                bulkCategoryId={bulkCategoryId}
                setBulkCategoryId={setBulkCategoryId}
                bulkUpdating={bulkUpdating}
              bulkError={bulkError}
              handleBulkCategoryUpdate={handleBulkCategoryUpdate}
              categories={categories}
              detailRef={detailRef}
              selectedCategory={selectedCategory}
              categoryMerchants={categoryMerchants}
              categoryMerchantsLoading={categoryMerchantsLoading}
              categoryMerchantsError={categoryMerchantsError}
              reassignSelections={reassignSelections}
              reassignError={reassignError}
              reassigningMerchant={reassigningMerchant}
              handleReassignSelectionChange={handleReassignSelectionChange}
              handleReassign={handleReassign}
              deletingTransactionId={deletingTransactionId}
            />
          </section>

            {data && (
              <section className="card data-quality">
                <header>
                  <div>
                    <p className="section-label">Data quality</p>
                    <h3>Risultato pulizia</h3>
                  </div>
                  <div className="metrics small">
                    <div>
                      <span className="metric-label">Transazioni totali</span>
                      <span className="metric-value">{data.total_transactions}</span>
                    </div>
                    <div>
                      <span className="metric-label">Merchant leggibili</span>
                      <span className="metric-value">{data.readable_merchants}</span>
                    </div>
                    <div>
                      <span className="metric-label">Readability</span>
                      <span className="metric-value">{formatPercentage(data.readable_ratio)}</span>
                    </div>
                  </div>
                </header>
                <div className="quality-grid">
                  <div>
                    <h4>Sample (Before / After)</h4>
                    {data.sample.length ? (
                      <table>
                        <thead>
                          <tr>
                            <th>Date</th>
                            <th>Merchant Raw</th>
                            <th>Merchant Clean</th>
                            <th>Amount</th>
                            <th>Category</th>
                          </tr>
                        </thead>
                        <tbody>
                          {data.sample.map((row, idx) => (
                            <tr key={`${row.merchant_clean}-${idx}`}>
                              <td>{row.date ?? "—"}</td>
                              <td>{row.merchant_raw ?? "—"}</td>
                              <td>{row.merchant_clean ?? "—"}</td>
                              <td>{row.amount ?? "—"}</td>
                              <td>{row.category ?? "—"}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    ) : (
                      <p>Nessun sample disponibile.</p>
                    )}
                  </div>
                  <div>
                    <h4>Category breakdown</h4>
                    {data.category_summary.length ? (
                      <table>
                        <thead>
                          <tr>
                            <th>Category</th>
                            <th>Count</th>
                            <th>Totale</th>
                          </tr>
                        </thead>
                        <tbody>
                          {data.category_summary.map((row) => (
                            <tr key={row.category}>
                              <td>{row.category}</td>
                              <td>{row.count}</td>
                              <td>{row.amount_sum.toFixed(2)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    ) : (
                      <p>Nessuna categoria trovata.</p>
                    )}
                    <div className="links">
                      {data.report_url && (
                        <a
                          className="link-button"
                          href={resolveApiAssetUrl(data.report_url)}
                          target="_blank"
                          rel="noopener noreferrer"
                        >
                          Apri report HTML
                        </a>
                      )}
                      {data.csv_url && (
                        <a
                          className="link-button"
                          href={resolveApiAssetUrl(data.csv_url)}
                          target="_blank"
                          rel="noopener noreferrer"
                        >
                          Scarica CSV pulito
                        </a>
                      )}
                    </div>
                  </div>
                </div>
              </section>
            )}
          </>
        )}
      </main>
    </div>
  );
};

export default App;
