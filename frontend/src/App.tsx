import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import "./App.css";
import BehaviorInsightsPanel from "./components/BehaviorInsightsPanel";
import InsightDashboard from "./components/InsightDashboard";
import CategoryTrendChart from "./components/CategoryTrendChart";
import CategoryManager from "./components/CategoryManager";
import { bulkUpdateTransactionCategory, fetchCategories, fetchTagSuggestions } from "./api";
import type { CategoryInfo, TagSuggestion } from "./api";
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

type TagInfo = {
  name: string;
  usage_count: number;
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

const API_BASE_URL = "http://localhost:8000";
const CLEAN_API_URL = `${API_BASE_URL}/clean`;

const resolveApiAssetUrl = (path: string) => {
  if (path.startsWith("http://") || path.startsWith("https://")) {
    return path;
  }
  return `${API_BASE_URL}${path}`;
};

const NAV_ITEMS = [
  "Dashboard",
  "Trends",
  "Accounts",
  "Budget",
  "Actuals",
  "Transactions",
  "Insight",
  "Insight Dashboard",
  "Settings",
];

const SECTION_ANCHORS: Record<string, string> = {
  Dashboard: "section-dashboard",
  Trends: "section-trends",
  Accounts: "section-transactions",
  Budget: "section-budget",
  Actuals: "section-actuals",
  Transactions: "section-transactions",
  Insight: "section-behavior-insights",
  "Insight Dashboard": "section-insight-dashboard",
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

const InfoIcon: React.FC<{ label: string }> = ({ label }) => {
  const [open, setOpen] = useState(false);
  return (
    <span className="info-wrapper">
      <button
        type="button"
        className="info-icon"
        aria-label={label}
        onClick={() => setOpen((prev) => !prev)}
        onBlur={() => setOpen(false)}
      >
        i
      </button>
      <span className={`info-tooltip${open ? " visible" : ""}`}>{label}</span>
    </span>
  );
};

const buildBudgetRows = (
  entries: MonthlyCategorySummary[],
  type: "income" | "expense"
): BudgetRow[] => {
  const fallback = type === "income" ? 2_000 : 400;
  return entries
    .map((entry) => {
      const actual = Math.abs(entry.amount_sum);
      const budget = CATEGORY_BUDGETS[entry.category_id] ?? fallback;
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

  const now = new Date();
  const [summaryYear, setSummaryYear] = useState(now.getFullYear());
  const [summaryMonth, setSummaryMonth] = useState(now.getMonth() + 1);
  const [summaryLoading, setSummaryLoading] = useState(false);
  const [summaryError, setSummaryError] = useState<string | null>(null);
  const [summaryData, setSummaryData] = useState<MonthlySummary | null>(null);
  const [categories, setCategories] = useState<CategoryInfo[]>([]);
  const [categoryListError, setCategoryListError] = useState<string | null>(null);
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
  const [tagDirectory, setTagDirectory] = useState<TagInfo[]>([]);
  const [tagDirectoryError, setTagDirectoryError] = useState<string | null>(null);
  const [tagDrafts, setTagDrafts] = useState<Record<number, string>>({});
  const [tagMutations, setTagMutations] = useState<Record<number, boolean>>({});
  const [tagActionError, setTagActionError] = useState<string | null>(null);
  const [tagSuggestionsByTx, setTagSuggestionsByTx] = useState<Record<number, TagSuggestion>>({});
  const [tagSuggestionLoading, setTagSuggestionLoading] = useState<Record<number, boolean>>({});
  const [tagSuggestionErrors, setTagSuggestionErrors] = useState<Record<number, string | null>>({});
  const [selectedTransactionIds, setSelectedTransactionIds] = useState<number[]>([]);
  const [bulkCategoryId, setBulkCategoryId] = useState("");
  const [bulkUpdating, setBulkUpdating] = useState(false);
  const [bulkError, setBulkError] = useState<string | null>(null);
  const detailRef = useRef<HTMLDivElement | null>(null);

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

  const refreshSummaryData = useCallback(async () => {
    const summary = await fetchMonthlySummary();
    setSummaryData(summary);
    return summary;
  }, [fetchMonthlySummary]);

  const loadTagDirectory = useCallback(async () => {
    setTagDirectoryError(null);
    try {
      const response = await fetch(`${API_BASE_URL}/tags`);
      if (!response.ok) {
        const payload = await response.json().catch(() => ({ detail: "Errore" }));
        throw new Error(payload.detail || "Impossibile caricare i tag");
      }
      const payload = (await response.json()) as TagInfo[];
      setTagDirectory(payload);
    } catch (err) {
      setTagDirectoryError((err as Error).message);
    }
  }, []);

  const refreshCategories = useCallback(async () => {
    try {
      const payload = await fetchCategories(API_BASE_URL);
      setCategories(payload);
      setCategoryListError(null);
    } catch (err) {
      const message =
        (err as Error).message || "Impossibile caricare le categorie";
      setCategoryListError(message);
      throw err;
    }
  }, [setCategoryListError, setCategories]);

  const handleSummaryLoad = useCallback(async () => {
    setSummaryError(null);
    setSummaryLoading(true);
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
    } finally {
      setSummaryLoading(false);
    }
  }, [refreshSummaryData]);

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

  const handleCategorySelect = useCallback(
    (category: MonthlyCategorySummary) => {
      setSelectedCategory(category);
      setShowMerchantRaw(false);
      setTagActionError(null);
      setTagDrafts({});
      setTagMutations({});
      setTagSuggestionsByTx({});
      setTagSuggestionErrors({});
      setTagSuggestionLoading({});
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

  const handleTagDraftChange = (transactionId: number, value: string) => {
    setTagDrafts((prev) => ({ ...prev, [transactionId]: value }));
  };

  const mutateTagForTransaction = async (
    transactionId: number,
    action: "add" | "remove",
    value: string
  ): Promise<boolean> => {
    if (!selectedCategory) return false;
    const trimmed = value.trim();
    if (!trimmed) return false;

    setTagActionError(null);
    setTagMutations((prev) => ({ ...prev, [transactionId]: true }));
    try {
      if (action === "add") {
        const response = await fetch(`${API_BASE_URL}/transactions/${transactionId}/tags`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({ tag: trimmed }),
        });
        if (!response.ok) {
          const payload = await response.json().catch(() => ({ detail: "Errore" }));
          throw new Error(payload.detail || "Impossibile aggiungere il tag");
        }
      } else {
        const query = new URLSearchParams({ tag: trimmed });
        const response = await fetch(
          `${API_BASE_URL}/transactions/${transactionId}/tags?${query.toString()}`,
          {
            method: "DELETE",
          }
        );
        if (!response.ok) {
          const payload = await response.json().catch(() => ({ detail: "Errore" }));
          throw new Error(payload.detail || "Impossibile rimuovere il tag");
        }
      }
      setTagDrafts((prev) => ({ ...prev, [transactionId]: "" }));
      await Promise.all([
        loadCategoryTransactions(selectedCategory.category_id),
        refreshSummaryData(),
        loadTagDirectory(),
      ]);
      return true;
    } catch (err) {
      setTagActionError((err as Error).message);
      return false;
    } finally {
      setTagMutations((prev) => ({ ...prev, [transactionId]: false }));
    }
  };

  const handleAddTag = (transactionId: number) => {
    const value = tagDrafts[transactionId] ?? "";
    void mutateTagForTransaction(transactionId, "add", value);
  };

  const handleRemoveTag = (transactionId: number, tag: string) => {
    void mutateTagForTransaction(transactionId, "remove", tag);
  };

  const handleFetchTagSuggestions = async (transactionId: number) => {
    setTagSuggestionErrors((prev) => ({ ...prev, [transactionId]: null }));
    setTagSuggestionLoading((prev) => ({ ...prev, [transactionId]: true }));
    try {
      const suggestion = await fetchTagSuggestions(API_BASE_URL, transactionId);
      setTagSuggestionsByTx((prev) => ({ ...prev, [transactionId]: suggestion }));
    } catch (err) {
      setTagSuggestionErrors((prev) => ({
        ...prev,
        [transactionId]: (err as Error).message || "Impossibile suggerire i tag",
      }));
    } finally {
      setTagSuggestionLoading((prev) => ({ ...prev, [transactionId]: false }));
    }
  };

  const handleApplySuggestedTag = async (transactionId: number, tag: string) => {
    if (tagMutations[transactionId]) return;
    const trimmed = tag.trim();
    if (!trimmed) return;
    const targetTx = categoryTransactions.find((tx) => tx.id === transactionId);
    if (!targetTx) return;
    const existingTags = [...(targetTx.tags ?? [])];
    if (existingTags.includes(trimmed)) return;

    setCategoryTransactions((prev) =>
      prev.map((tx) =>
        tx.id === transactionId ? { ...tx, tags: [...existingTags, trimmed] } : tx
      )
    );
    const success = await mutateTagForTransaction(transactionId, "add", trimmed);
    if (!success) {
      setCategoryTransactions((prev) =>
        prev.map((tx) =>
          tx.id === transactionId ? { ...tx, tags: existingTags } : tx
        )
      );
    }
  };

  useEffect(() => {
    void handleSummaryLoad();
  }, [handleSummaryLoad]);

  useEffect(() => {
    void loadTagDirectory();
  }, [loadTagDirectory]);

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

  const incomeBudgetRows = useMemo(() => {
    if (!summaryData) return [] as BudgetRow[];
    const entries = summaryData.by_category.filter((item) => item.amount_sum > 0);
    return buildBudgetRows(entries, "income");
  }, [summaryData]);

  const expenseBudgetRows = useMemo(() => {
    if (!summaryData) return [] as BudgetRow[];
    const entries = summaryData.by_category.filter((item) => item.amount_sum < 0);
    return buildBudgetRows(entries, "expense");
  }, [summaryData]);

  const totalIncome = summaryData?.total_income ?? 0;
  const totalExpenses = Math.abs(summaryData?.total_expenses ?? 0);
  const netResult = summaryData?.net ?? 0;
  const totalSavings = Math.max(netResult, 0);

  const totalIncomeBudget = incomeBudgetRows.reduce((sum, row) => sum + row.budget, 0);
  const totalExpenseBudget = expenseBudgetRows.reduce((sum, row) => sum + row.budget, 0);

  const summaryStats = summaryData
    ? [
        {
          label: "Entrate totali",
          value: formatCurrency(totalIncome),
          helper: totalIncomeBudget ? `Budget ${formatCurrency(totalIncomeBudget)}` : undefined,
        },
        {
          label: "Spese totali",
          value: formatCurrency(totalExpenses),
          helper: totalExpenseBudget ? `Budget ${formatCurrency(totalExpenseBudget)}` : undefined,
        },
        {
          label: "Netto",
          value: formatCurrency(netResult),
          helper: netResult >= 0 ? "Surplus" : "Deficit",
        },
      ]
    : [];

  const topMerchants = summaryData?.top_merchants ?? [];
  const categoryBreakdownRows = summaryData?.by_category ?? [];
  const categoryVolume = useMemo(
    () => categoryBreakdownRows.reduce((sum, row) => sum + Math.abs(row.amount_sum), 0),
    [categoryBreakdownRows]
  );
  const selectedTransactionSet = useMemo(
    () => new Set(selectedTransactionIds),
    [selectedTransactionIds]
  );
  const allTransactionsSelected =
    categoryTransactions.length > 0 &&
    selectedTransactionIds.length === categoryTransactions.length;

  const savingsBreakdown = useMemo(() => {
    const base = totalSavings || 0;
    return [
      {
        label: "Conto Risparmio",
        actual: base * 0.6,
        budget: 2000,
        color: "#3b82f6",
      },
      {
        label: "Chequing Account",
        actual: base * 0.25,
        budget: 1200,
        color: "#38bdf8",
      },
      {
        label: "Emergency Fund",
        actual: base * 0.15,
        budget: 1500,
        color: "#0ea5e9",
      },
    ];
  }, [totalSavings]);

  const savingsBudgetTotal = savingsBreakdown.reduce((sum, item) => sum + item.budget, 0);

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
      label: "Unknown items",
      value: unallocatedAmount ? formatCurrency(Math.abs(unallocatedAmount)) : "0",
      helper: "Seleziona categoria 'Non riconosciuto' per sistemare",
    },
  ];

  const donutCharts = [
    {
      title: "Income",
      total: totalIncome,
      rows: incomeBudgetRows,
    },
    {
      title: "Expenses",
      total: totalExpenses,
      rows: expenseBudgetRows,
    },
    {
      title: "Savings",
      total: totalSavings,
      rows: savingsBreakdown.map((item) => ({
        category_id: item.label,
        label: item.label,
        actual: item.actual,
        budget: item.budget,
        difference: item.budget - item.actual,
        completion: item.budget === 0 ? 0 : item.actual / item.budget,
        type: "income" as const,
      })),
    },
  ];

  const trendRows = trendType === "income" ? incomeBudgetRows : expenseBudgetRows;
  const trendTitle = trendType === "income" ? "Income focus" : "Expense focus";

  const kpiCards = [
    {
      title: "Actual Income",
      value: formatCurrency(totalIncome),
      helper:
        totalIncomeBudget > 0
          ? `${formatPercentage(totalIncome / totalIncomeBudget)} del budget`
          : "",
      accent: "#22c55e",
    },
    {
      title: "Actual Expenses",
      value: formatCurrency(totalExpenses),
      helper:
        totalExpenseBudget > 0
          ? `${formatPercentage(totalExpenses / totalExpenseBudget)} del budget`
          : "",
      accent: "#ef4444",
    },
    {
      title: "Actual Savings",
      value: formatCurrency(totalSavings),
      helper:
        savingsBudgetTotal > 0
          ? `${formatPercentage(totalSavings / savingsBudgetTotal)} del target`
          : "",
      accent: "#3b82f6",
    },
    {
      title: "Net Worth",
      value: formatCurrency(BASE_NET_WORTH + (summaryData?.net ?? 0)),
      helper: "Aggiornato con i dati mensili",
      accent: "#8b5cf6",
    },
  ];

  const handleBudgetRowClick = (categoryId: string) => {
    if (!summaryData) return;
    const target = summaryData.by_category.find((item) => item.category_id === categoryId);
    if (target) {
      handleCategorySelect(target);
    }
  };

  const chartLegendForRow = (row: BudgetRow) =>
    CATEGORY_COLORS[row.category_id] ?? "#cbd5f5";

  const donutStyle = (rows: BudgetRow[]) => {
    const total = rows.reduce((sum, row) => sum + row.actual, 0);
    if (total === 0) {
      return "#e5e7eb";
    }
    let start = 0;
    const segments: string[] = [];
    rows.forEach((row) => {
      if (row.actual <= 0) return;
      const part = row.actual / total;
      const from = start * 360;
      const to = (start + part) * 360;
      start += part;
      segments.push(`${chartLegendForRow(row)} ${from}deg ${to}deg`);
    });
    if (!segments.length) {
      return "#e5e7eb";
    }
    return `conic-gradient(${segments.join(", ")})`;
  };

  const trendMax = trendRows.reduce((max, row) => Math.max(max, row.actual), 0);

  const transactionsHelperMessage = selectedCategory
    ? `Mostrati ${categoryTransactions.length} movimenti in ${selectedCategory.label}`
    : "Seleziona una categoria dalle tabelle budget";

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
          <div className="pill">
            <span role="img" aria-hidden>
              🔔
            </span>
            <span>Notifications</span>
          </div>
          <div className="pill success">
            {unallocatedAmount && Math.abs(unallocatedAmount) > 0
              ? `${formatCurrency(Math.abs(unallocatedAmount))} unallocated`
              : "0 unallocated items"}
          </div>
          <div className="avatar">A</div>
        </div>
      </header>

      <main className="dashboard">
        <section id="section-dashboard" className="card welcome-card">
          <div className="welcome-copy">
            <p className="welcome-eyebrow">Dashboard</p>
            <h1>Controlla budget e spese con una sola occhiata</h1>
            <p>
              Periodo selezionato: <strong>{monthName}</strong> {summaryYear}. Aggiorna i
              dati per sincronizzare nuove transazioni pulite.
            </p>
          </div>
          <form className="period-form" onSubmit={(e) => e.preventDefault()}>
            <label>
              Anno
              <input
                type="number"
                value={summaryYear}
                onChange={(event) => setSummaryYear(Number(event.target.value))}
              />
            </label>
            <label>
              Mese
              <select
                value={summaryMonth}
                onChange={(event) => setSummaryMonth(Number(event.target.value))}
              >
                {monthOptions.map((label, index) => (
                  <option key={label} value={index + 1}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            <button type="button" onClick={handleSummaryLoad} disabled={summaryLoading}>
              {summaryLoading ? "Caricamento..." : "Carica riepilogo"}
            </button>
            {summaryError && <span className="form-error">{summaryError}</span>}
          </form>
        </section>

        <section className="card summary-panel" id="section-summary">
          <header>
            <div>
              <p className="section-label">Monthly summary</p>
              <h2>Riepilogo {monthName}</h2>
            </div>
            <span className="summary-period">
              {monthName} {summaryYear}
            </span>
          </header>
          {summaryData ? (
            <>
              <div className="summary-stats">
                {summaryStats.map((stat) => (
                  <div key={stat.label} className="summary-stat">
                    <p className="summary-stat-label">{stat.label}</p>
                    <p className="summary-stat-value">{stat.value}</p>
                    {stat.helper && <small>{stat.helper}</small>}
                  </div>
                ))}
              </div>
              <div className="summary-tables">
                <div className="summary-table">
                  <div className="summary-table-header">
                    <h4>Category breakdown</h4>
                    <small>{categoryBreakdownRows.length} categorie</small>
                  </div>
                  {categoryBreakdownRows.length ? (
                    <table>
                      <thead>
                        <tr>
                          <th>Categoria</th>
                          <th>Tipo</th>
                          <th>Totale</th>
                          <th>Quota</th>
                        </tr>
                      </thead>
                      <tbody>
                        {categoryBreakdownRows.map((row) => {
                          const share = categoryVolume > 0 ? Math.abs(row.amount_sum) / categoryVolume : 0;
                          const isIncome = row.amount_sum >= 0;
                          return (
                            <tr key={row.category_id}>
                              <td>{row.label}</td>
                              <td>
                                <span className={`summary-type ${isIncome ? "income" : "expense"}`}>
                                  {isIncome ? "Entrate" : "Spese"}
                                </span>
                              </td>
                              <td>{formatCurrency(Math.abs(row.amount_sum))}</td>
                              <td>{formatPercentage(share)}</td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  ) : (
                    <p className="summary-empty">Nessuna categoria per il mese selezionato.</p>
                  )}
                </div>
                {topMerchants.length > 0 && (
                  <div className="summary-table">
                    <div className="summary-table-header">
                      <h4>Top merchants</h4>
                      <small>{topMerchants.length} merchant</small>
                    </div>
                    <table>
                      <thead>
                        <tr>
                          <th>Merchant</th>
                          <th>Totale</th>
                          <th>Transazioni</th>
                        </tr>
                      </thead>
                      <tbody>
                        {topMerchants.map((merchant, index) => (
                          <tr key={merchant.merchant_clean || `merchant-${index}`}>
                            <td>{merchant.merchant_clean || "—"}</td>
                            <td>{formatCurrency(Math.abs(merchant.total_spent))}</td>
                            <td>{merchant.transactions_count}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </>
          ) : (
            <p className="summary-empty">Carica un riepilogo per mostrare le metriche mensili.</p>
          )}
        </section>

        <section className="kpi-grid">
          {kpiCards.map((card) => (
            <article key={card.title} className="card kpi-card">
              <div className="kpi-indicator" style={{ backgroundColor: card.accent }} />
              <div className="kpi-header">
                <p className="kpi-label">{card.title}</p>
                {card.helper && <InfoIcon label={card.helper} />}
              </div>
              <p className="kpi-value">{card.value}</p>
            </article>
          ))}
        </section>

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
                    <th className="with-info">
                      Completion <InfoIcon label="Rapporto tra actual e budget per categoria" />
                    </th>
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
                      <td>
                        <div className="progress">
                          <div
                            className="progress-value income"
                            style={{ width: `${Math.min(row.completion, 1) * 100}%` }}
                          />
                        </div>
                        {formatPercentage(row.completion)}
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
                    <th className="with-info">
                      Completion <InfoIcon label="Rapporto tra actual e budget per categoria" />
                    </th>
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
                      <td>
                        <div className="progress">
                          <div
                            className="progress-value expense"
                            style={{ width: `${Math.min(row.completion, 1) * 100}%` }}
                          />
                        </div>
                        {formatPercentage(row.completion)}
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

        <section id="section-actuals" className="chart-grid">
          {donutCharts.map((chart) => (
            <article key={chart.title} className="card donut-card">
              <header>
                <p className="section-label">Category breakdown</p>
                <h3>{chart.title}</h3>
              </header>
              {chart.rows.length ? (
                <div className="donut-layout">
                  <div className="donut" style={{ background: donutStyle(chart.rows) }}>
                    <div className="donut-inner">
                      <p>{formatCurrency(chart.total)}</p>
                      <span>Totale</span>
                    </div>
                  </div>
                  <ul>
                    {chart.rows.slice(0, 5).map((row) => (
                      <li key={row.category_id}>
                        <span
                          className="legend-dot"
                          style={{ backgroundColor: chartLegendForRow(row) }}
                        />
                        <div>
                          <p>{row.label}</p>
                          <small>{formatCurrency(row.actual)}</small>
                        </div>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : (
                <p>Nessun dato disponibile.</p>
              )}
            </article>
          ))}
        </section>

        <section className="highlight-grid">
          {highlightCards.map((item) => (
            <article key={item.label} className="card highlight-card">
              <div className="highlight-header">
                <p className="highlight-label">{item.label}</p>
                {item.helper && <InfoIcon label={item.helper} />}
              </div>
              <p className="highlight-value">{item.value}</p>
            </article>
          ))}
        </section>

        <section id="section-behavior-insights">
          <BehaviorInsightsPanel
            apiBaseUrl={API_BASE_URL}
            year={summaryYear}
            month={summaryMonth}
          />
        </section>

        <section id="section-insight-dashboard">
          <InsightDashboard apiBaseUrl={API_BASE_URL} year={summaryYear} month={summaryMonth} />
        </section>

        <section className="card tag-insights" id="section-tags">
          <header>
            <div>
              <p className="section-label">Tag insights</p>
              <div className="title-with-info">
                <h3>Emozioni & eventi</h3>
                <InfoIcon label="Applica tag alle transazioni per trovare pattern personali" />
              </div>
            </div>
          </header>
          {summaryData && summaryData.by_tag.length ? (
            <ul className="tag-stats">
              {summaryData.by_tag.slice(0, 6).map((row) => (
                <li key={row.tag}>
                  <span>{row.tag}</span>
                  <small>{formatCurrency(Math.abs(row.amount_sum))}</small>
                </li>
              ))}
            </ul>
          ) : (
            <p>Nessun tag applicato nel periodo selezionato.</p>
          )}
          <div className="tag-library">
            <div className="title-with-info">
              <h4>Libreria tag</h4>
              <InfoIcon label="Tag disponibili per assegnare emozioni, eventi o contesti" />
            </div>
            {tagDirectoryError && <div className="error">{tagDirectoryError}</div>}
            {tagDirectory.length ? (
              <div className="tag-chips library">
                {tagDirectory.map((tag) => (
                  <span key={tag.name} className="tag-chip inert">
                    {tag.name}
                    <small>{tag.usage_count}</small>
                  </span>
                ))}
              </div>
            ) : (
              <p>Nessun tag salvato, aggiungine uno dalle transazioni.</p>
            )}
          </div>
        </section>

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
                  <li key={row.category_id}>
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

          <article className="card transactions-card">
            <header>
              <div>
                <p className="section-label">Transactions</p>
                <div className="title-with-info">
                  <h3>Feed categoria</h3>
                  <InfoIcon label={transactionsHelperMessage} />
                </div>
              </div>
              <label className="toggle">
                <input
                  type="checkbox"
                  checked={showMerchantRaw}
                  onChange={(event) => setShowMerchantRaw(event.target.checked)}
                />
                Mostra merchant raw
              </label>
            </header>
            {categoryTransactionsError && <div className="error">{categoryTransactionsError}</div>}
            {tagActionError && <div className="error">{tagActionError}</div>}
            {categoryTransactionsLoading ? (
              <p>Caricamento transazioni...</p>
            ) : categoryTransactions.length ? (
              <ul className="transaction-feed">
                {categoryTransactions.slice(0, 6).map((tx) => {
                  const txTags = tx.tags ?? [];
                  const suggestion = tagSuggestionsByTx[tx.id];
                  const suggestionError = tagSuggestionErrors[tx.id];
                  const suggestionLoading = tagSuggestionLoading[tx.id];
                  return (
                    <li key={tx.id}>
                      <div className="transaction-head">
                        <div>
                          <p className="merchant-name">{tx.merchant_clean}</p>
                          {showMerchantRaw && <small>{tx.merchant_raw}</small>}
                          <small>{tx.date}</small>
                        </div>
                        <div className="transaction-amount">
                          <span>{formatCurrency(tx.amount)}</span>
                          <button type="button" onClick={() => handleDeleteTransaction(tx.id)}>
                            {deletingTransactionId === tx.id ? "..." : "Elimina"}
                          </button>
                        </div>
                      </div>
                      <div className="tag-row">
                        <div className="tag-chips">
                          {txTags.length ? (
                            txTags.map((tag) => (
                              <button
                                type="button"
                                className="tag-chip"
                                key={`${tx.id}-${tag}`}
                                onClick={() => handleRemoveTag(tx.id, tag)}
                              >
                                {tag} ×
                              </button>
                            ))
                          ) : (
                            <span className="no-tags">Nessun tag</span>
                          )}
                        </div>
                        <div className="tag-input-row">
                          <input
                            type="text"
                            value={tagDrafts[tx.id] ?? ""}
                            onChange={(event) => handleTagDraftChange(tx.id, event.target.value)}
                            placeholder="Aggiungi tag"
                          />
                          <button
                            type="button"
                            onClick={() => handleAddTag(tx.id)}
                            disabled={
                              tagMutations[tx.id] ||
                              ((tagDrafts[tx.id]?.trim().length ?? 0) === 0)
                            }
                          >
                            {tagMutations[tx.id] ? "..." : "Tagga"}
                          </button>
                        </div>
                        <div className="tag-suggestion-actions">
                          <button
                            type="button"
                            onClick={() => handleFetchTagSuggestions(tx.id)}
                            disabled={Boolean(suggestionLoading)}
                          >
                            {suggestionLoading ? "..." : "Suggerisci tag AI"}
                          </button>
                          {suggestionError && (
                            <small className="tag-suggestion-error">{suggestionError}</small>
                          )}
                        </div>
                        {suggestion && (
                          <div className="tag-suggestion-panel">
                            <small className="tag-suggestion-reason">{suggestion.reason}</small>
                            {suggestion.suggested_tags.length ? (
                              <div className="tag-chips">
                                {suggestion.suggested_tags.map((suggestedTag) => {
                                  const applied = txTags.includes(suggestedTag);
                                  return (
                                    <button
                                      type="button"
                                      key={`${tx.id}-suggestion-${suggestedTag}`}
                                      className={`tag-chip suggestion${applied ? " applied" : ""}`}
                                      onClick={() => handleApplySuggestedTag(tx.id, suggestedTag)}
                                      disabled={applied || Boolean(tagMutations[tx.id])}
                                    >
                                      {suggestedTag}
                                      {applied && <span>✓</span>}
                                    </button>
                                  );
                                })}
                              </div>
                            ) : (
                              <small className="tag-suggestion-empty">
                                Nessun tag suggerito, riprova più tardi.
                              </small>
                            )}
                          </div>
                        )}
                      </div>
                    </li>
                  );
                })}
              </ul>
            ) : (
              <p>Inizia selezionando una categoria o importa dati.</p>
            )}
          </article>
        </section>

        <section id="section-settings" className="card data-actions">
          <div>
            <p className="section-label">Ingestion</p>
            <h3>Carica estratti e pulizia</h3>
            <p>
              Trascina i CSV/XLS di banca per pulire i merchant e popolare il dashboard. Il processo
              dura meno di un minuto.
            </p>
          </div>
          <form onSubmit={handleSubmit} className="upload-form">
            <label className="upload-input">
              <span>Seleziona file</span>
              <input type="file" multiple accept=".csv,.xls,.xlsx" onChange={handleFileChange} />
            </label>
            {files.length > 0 && (
              <ul>
                {files.map((file) => (
                  <li key={file.name}>{file.name}</li>
                ))}
              </ul>
            )}
            <button type="submit" disabled={loading}>
              {loading ? "Elaborazione..." : "Pulisci estratti"}
            </button>
            {error && <p className="form-error">{error}</p>}
            {!error && data && !loading && (
              <p className="form-success">
                Pulizia completata: {data.total_transactions} transazioni elaborate (
                {formatPercentage(data.readable_ratio)} leggibili).
              </p>
            )}
          </form>
        </section>

        <section id="section-category-manager" className="card category-manager-card">
          <header>
            <div>
              <p className="section-label">Categorie</p>
              <div className="title-with-info">
                <h3>Gestione categorie</h3>
                <InfoIcon label="Crea, rinomina o elimina le categorie disponibili." />
              </div>
            </div>
          </header>
          <CategoryManager
            apiBaseUrl={API_BASE_URL}
            categories={categories}
            errorMessage={categoryListError}
            onRefreshCategories={refreshCategories}
            onError={setCategoryListError}
          />
        </section>

        <section id="section-transactions" className="card drilldown-card" ref={detailRef}>
          <header>
            <div>
              <p className="section-label">Dettaglio categoria</p>
              <div className="title-with-info">
                <h3>
                  {selectedCategory ? `Focus: ${selectedCategory.label}` : "Seleziona una categoria"}
                </h3>
                <InfoIcon label="Gestisci merchant, tag e transazioni della categoria selezionata." />
              </div>
            </div>
          </header>
          {selectedCategory && (
            <CategoryTrendChart
              apiBaseUrl={API_BASE_URL}
              categoryId={selectedCategory.category_id}
            />
          )}
          {categoryMerchantsError && <div className="error">{categoryMerchantsError}</div>}
          {reassignError && <div className="error">{reassignError}</div>}
          {categoryListError && <div className="error">{categoryListError}</div>}
          <div className="drilldown-grid">
            <div>
              {categoryMerchantsLoading ? (
                <p>Caricamento merchant...</p>
              ) : categoryMerchants.length ? (
                <table>
                  <thead>
                    <tr>
                      <th>Merchant</th>
                      {showMerchantRaw && <th>Merchant raw</th>}
                      <th>Totale</th>
                      <th>Transazioni</th>
                      <th>Riassegna</th>
                    </tr>
                  </thead>
                  <tbody>
                    {categoryMerchants.map((merchant) => (
                      <tr key={merchant.merchant_clean}>
                        <td>{merchant.merchant_clean || "—"}</td>
                        {showMerchantRaw && (
                          <td>
                            {merchant.merchant_raw_samples.length
                              ? merchant.merchant_raw_samples.join(", ")
                              : "—"}
                          </td>
                        )}
                        <td>{formatCurrency(Math.abs(merchant.amount_sum))}</td>
                        <td>{merchant.transactions_count}</td>
                        <td>
                          <div className="merchant-actions">
                            <select
                              value={reassignSelections[merchant.merchant_clean] ?? ""}
                              onChange={(event) =>
                                handleReassignSelectionChange(
                                  merchant.merchant_clean,
                                  event.target.value
                                )
                              }
                              disabled={reassigningMerchant === merchant.merchant_clean}
                            >
                              <option value="">Sposta in...</option>
                              {categories.map((categoryOption) => (
                                <option key={categoryOption.id} value={categoryOption.id}>
                                  {categoryOption.label}
                                </option>
                              ))}
                            </select>
                            <button
                              type="button"
                              disabled={
                                !reassignSelections[merchant.merchant_clean] ||
                                reassigningMerchant === merchant.merchant_clean
                              }
                              onClick={() => handleReassign(merchant.merchant_clean)}
                            >
                              Salva
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : (
                <p>Seleziona una categoria per vedere i merchant principali.</p>
              )}
            </div>
            <div>
              {categoryTransactionsLoading ? (
                <p>Caricamento transazioni...</p>
              ) : categoryTransactions.length ? (
                <>
                  {selectedCategory && (
                    <div className="bulk-category-panel">
                      <div className="bulk-summary">
                        <span>
                          {selectedTransactionIds.length}{" "}
                          {selectedTransactionIds.length === 1
                            ? "transazione selezionata"
                            : "transazioni selezionate"}
                        </span>
                        {categoryTransactions.length > 0 && (
                          <button
                            type="button"
                            className="ghost-button"
                            onClick={() => handleSelectAllTransactions(true)}
                          >
                            Seleziona tutte
                          </button>
                        )}
                        {selectedTransactionIds.length > 0 && (
                          <button type="button" className="ghost-button" onClick={clearTransactionSelection}>
                            Azzera selezione
                          </button>
                        )}
                      </div>
                      <div className="bulk-controls">
                        <select value={bulkCategoryId} onChange={(event) => setBulkCategoryId(event.target.value)}>
                          <option value="">Sposta in...</option>
                          {categories.map((categoryOption) => (
                            <option key={categoryOption.id} value={categoryOption.id}>
                              {categoryOption.label}
                            </option>
                          ))}
                        </select>
                        <button
                          type="button"
                          className="primary-button"
                          disabled={
                            bulkUpdating ||
                            !bulkCategoryId ||
                            !selectedCategory ||
                            !selectedTransactionIds.length
                          }
                          onClick={handleBulkCategoryUpdate}
                        >
                          {bulkUpdating ? "Aggiornamento..." : "Aggiorna categoria"}
                        </button>
                      </div>
                      {bulkError && <div className="error">{bulkError}</div>}
                    </div>
                  )}
                  <table>
                    <thead>
                    <tr>
                      <th>
                        <input
                          type="checkbox"
                          checked={allTransactionsSelected}
                          onChange={(event) => handleSelectAllTransactions(event.target.checked)}
                        />
                      </th>
                      <th>Data</th>
                      <th>Merchant</th>
                      <th>Importo</th>
                      <th>Tag</th>
                      <th>Azione</th>
                    </tr>
                  </thead>
                  <tbody>
                    {categoryTransactions.map((tx) => (
                      <tr key={tx.id}>
                        <td>
                          <input
                            type="checkbox"
                            checked={selectedTransactionSet.has(tx.id)}
                            onChange={(event) => toggleTransactionSelection(tx.id, event.target.checked)}
                          />
                        </td>
                        <td>{tx.date}</td>
                        <td>
                          <strong>{tx.merchant_clean}</strong>
                          {showMerchantRaw && <div>{tx.merchant_raw}</div>}
                        </td>
                        <td>{formatCurrency(tx.amount)}</td>
                        <td>
                          {(tx.tags ?? []).length ? (
                            <span>{(tx.tags ?? []).join(", ")}</span>
                          ) : (
                            <span className="no-tags">—</span>
                          )}
                        </td>
                        <td>
                          <button type="button" onClick={() => handleDeleteTransaction(tx.id)}>
                            {deletingTransactionId === tx.id ? "Eliminazione..." : "Elimina"}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                </>
              ) : (
                <p>Nessuna transazione per il mese selezionato.</p>
              )}
            </div>
          </div>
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
      </main>
    </div>
  );
};

export default App;
