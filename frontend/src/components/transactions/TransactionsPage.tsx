import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  bulkUpdateTransactionCategory,
  fetchMonthlyTransactions,
} from "../../api";
import type { CategoryInfo, CategoryMerchant, DailyTransaction } from "../../api";
import { formatCurrency } from "../../utils/formatting";
import { UndoToast } from "../common/UndoToast";
import { useUndoableDelete } from "../../hooks/useUndoableDelete";
import { SkeletonList } from "../common/Skeleton";

type TransactionsPageProps = {
  apiBaseUrl: string;
  year: number;
  month: number;
  categories: CategoryInfo[];
  initialCategoryId?: string | null;
  onInitialCategoryConsumed?: () => void;
  onCategoryContextChange?: (categoryId: string) => void;
  categoryMerchants: CategoryMerchant[];
  categoryMerchantsLoading: boolean;
  categoryMerchantsError: string | null;
  reassignSelections: Record<string, string>;
  reassignError: string | null;
  reassigningMerchant: string | null;
  onReassignSelectionChange: (merchant: string, categoryId: string) => void;
  onReassign: (merchant: string) => Promise<void>;
  importData: {
    total_transactions: number;
    readable_merchants: number;
    readable_ratio: number;
    sample: Array<{
      date: string | null;
      merchant_raw: string | null;
      merchant_clean: string | null;
      amount: number | null;
      category: string | null;
      source_file: string | null;
    }>;
    category_summary: Array<{ category: string; count: number; amount_sum: number }>;
    report_url?: string | null;
    csv_url?: string | null;
  } | null;
  resolveAssetUrl: (path: string) => string;
  onRefreshAfterMutation: () => Promise<void>;
};

const typeLabels: Record<string, string> = {
  income: "Entrata",
  expense: "Spesa",
  refund: "Rimborso",
  transfer: "Giroconto",
  saved: "Risparmio",
};

const TransactionsPage: React.FC<TransactionsPageProps> = ({
  apiBaseUrl,
  year,
  month,
  categories,
  initialCategoryId,
  onInitialCategoryConsumed,
  onCategoryContextChange,
  categoryMerchants,
  categoryMerchantsLoading,
  categoryMerchantsError,
  reassignSelections,
  reassignError,
  reassigningMerchant,
  onReassignSelectionChange,
  onReassign,
  importData,
  resolveAssetUrl,
  onRefreshAfterMutation,
}) => {
  const [activeTab, setActiveTab] = useState<"movements" | "merchants" | "import">("movements");
  const [transactions, setTransactions] = useState<DailyTransaction[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [showMerchantRaw, setShowMerchantRaw] = useState(false);
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [bulkCategoryId, setBulkCategoryId] = useState("");
  const [bulkUpdating, setBulkUpdating] = useState(false);
  const [bulkError, setBulkError] = useState<string | null>(null);

  const loadTransactions = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const payload = await fetchMonthlyTransactions(apiBaseUrl, year, month);
      setTransactions(payload.transactions);
    } catch (err) {
      setError((err as Error).message || "Impossibile caricare le transazioni.");
      setTransactions([]);
    } finally {
      setLoading(false);
    }
  }, [apiBaseUrl, month, year]);

  useEffect(() => {
    void loadTransactions();
    setSelectedIds([]);
  }, [loadTransactions]);

  useEffect(() => {
    if (!initialCategoryId) return;
    setCategoryFilter(initialCategoryId);
    setActiveTab("movements");
    onCategoryContextChange?.(initialCategoryId);
    onInitialCategoryConsumed?.();
  }, [initialCategoryId, onCategoryContextChange, onInitialCategoryConsumed]);

  useEffect(() => {
    setSelectedIds((prev) => prev.filter((id) => transactions.some((tx) => tx.id === id)));
  }, [transactions]);

  const commitDelete = useCallback(
    async (transactionId: number) => {
      try {
        const response = await fetch(`${apiBaseUrl}/transactions/${transactionId}`, { method: "DELETE" });
        if (!response.ok) {
          const payload = await response.json().catch(() => ({ detail: "Errore" }));
          throw new Error(payload.detail || "Impossibile eliminare la transazione.");
        }
        await loadTransactions();
        await onRefreshAfterMutation();
        if (categoryFilter) onCategoryContextChange?.(categoryFilter);
      } catch (err) {
        setError((err as Error).message || "Impossibile eliminare la transazione.");
        throw err;
      }
    },
    [apiBaseUrl, categoryFilter, loadTransactions, onCategoryContextChange, onRefreshAfterMutation]
  );

  const { hiddenIds, request: requestDelete, toast: undoToast } = useUndoableDelete(commitDelete);

  const filteredTransactions = useMemo(() => {
    const needle = search.trim().toLowerCase();
    return transactions.filter((tx) => {
      if (hiddenIds.has(tx.id)) return false;
      if (categoryFilter && tx.category_id !== categoryFilter) return false;
      if (typeFilter && tx.transaction_type !== typeFilter) return false;
      if (!needle) return true;
      const haystack = [tx.merchant_clean, tx.merchant_raw, tx.category_label, tx.tags.join(" ")]
        .join(" ")
        .toLowerCase();
      return haystack.includes(needle);
    });
  }, [categoryFilter, hiddenIds, search, transactions, typeFilter]);

  const selectedSet = useMemo(() => new Set(selectedIds), [selectedIds]);
  const totals = useMemo(
    () =>
      filteredTransactions.reduce(
        (acc, tx) => {
          if (tx.transaction_type === "income") acc.income += tx.amount;
          if (tx.transaction_type === "expense") acc.expenses += tx.amount;
          return acc;
        },
        { income: 0, expenses: 0 }
      ),
    [filteredTransactions]
  );

  const handleCategoryFilterChange = (value: string) => {
    setCategoryFilter(value);
    setSelectedIds([]);
    if (value) onCategoryContextChange?.(value);
  };

  const toggleSelected = (id: number, selected: boolean) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (selected) next.add(id);
      else next.delete(id);
      return Array.from(next);
    });
  };

  const toggleAll = (selected: boolean) => {
    setSelectedIds(selected ? filteredTransactions.map((tx) => tx.id) : []);
  };

  const clearSelection = () => {
    setSelectedIds([]);
    setBulkCategoryId("");
    setBulkError(null);
  };

  const handleBulkUpdate = async () => {
    if (!selectedIds.length || !bulkCategoryId) {
      setBulkError("Seleziona almeno una transazione e una categoria.");
      return;
    }
    setBulkUpdating(true);
    setBulkError(null);
    try {
      await bulkUpdateTransactionCategory(apiBaseUrl, selectedIds, bulkCategoryId);
      clearSelection();
      await loadTransactions();
      await onRefreshAfterMutation();
      if (categoryFilter) onCategoryContextChange?.(categoryFilter);
    } catch (err) {
      setBulkError((err as Error).message || "Impossibile aggiornare le categorie.");
    } finally {
      setBulkUpdating(false);
    }
  };

  const handleDelete = (transaction: DailyTransaction) => {
    setError(null);
    setSelectedIds((ids) => ids.filter((id) => id !== transaction.id));
    const name = transaction.merchant_clean || transaction.merchant_raw || "Transazione";
    requestDelete(transaction.id, `${name} eliminata`);
  };

  const handleMerchantReassign = async (merchant: string) => {
    setError(null);
    try {
      await onReassign(merchant);
      await loadTransactions();
      await onRefreshAfterMutation();
      if (categoryFilter) onCategoryContextChange?.(categoryFilter);
    } catch (err) {
      setError((err as Error).message || "Impossibile aggiornare il merchant.");
    }
  };

  return (
    <section id="section-transactions" className="page-section transactions-workspace">
      <header className="page-hero transactions-hero">
        <div>
          <p className="section-label">Transactions</p>
          <h2>Movimenti, correzioni merchant e import</h2>
          <p>Le transazioni del mese sono consultabili subito. I filtri restringono, non sbloccano la pagina.</p>
        </div>
        <div className="budget-hero-stats">
          <span><strong>{filteredTransactions.length}</strong> movimenti</span>
          <span><strong>{formatCurrency(totals.income)}</strong> entrate</span>
          <span><strong>{formatCurrency(Math.abs(totals.expenses))}</strong> uscite</span>
        </div>
      </header>

      <div className="transactions-tabs" role="tablist" aria-label="Sezioni transazioni">
        <button type="button" className={activeTab === "movements" ? "active" : ""} onClick={() => setActiveTab("movements")}>Movimenti</button>
        <button type="button" className={activeTab === "merchants" ? "active" : ""} onClick={() => setActiveTab("merchants")}>Merchant & categorie</button>
        <button type="button" className={activeTab === "import" ? "active" : ""} onClick={() => setActiveTab("import")}>Import / qualità</button>
      </div>

      {activeTab === "movements" && (
        <section className="card transactions-list-card">
          <div className="transactions-toolbar">
            <label>
              Cerca
              <input value={search} placeholder="Merchant, categoria, tag..." onChange={(event) => setSearch(event.target.value)} />
            </label>
            <label>
              Categoria
              <select value={categoryFilter} onChange={(event) => handleCategoryFilterChange(event.target.value)}>
                <option value="">Tutte</option>
                {categories.map((category) => <option key={category.id} value={category.id}>{category.label}</option>)}
              </select>
            </label>
            <label>
              Tipo
              <select value={typeFilter} onChange={(event) => setTypeFilter(event.target.value)}>
                <option value="">Tutti</option>
                <option value="expense">Spese</option>
                <option value="income">Entrate</option>
                <option value="refund">Rimborsi</option>
                <option value="transfer">Giroconti</option>
                <option value="saved">Risparmio</option>
              </select>
            </label>
            <label className="toggle inline-toggle">
              <input type="checkbox" checked={showMerchantRaw} onChange={(event) => setShowMerchantRaw(event.target.checked)} />
              Raw merchant
            </label>
          </div>

          {selectedIds.length > 0 && (
            <div className="bulk-category-panel transactions-bulk-panel">
              <div className="bulk-summary">
                <strong>{selectedIds.length}</strong> selezionate
                <button type="button" className="ghost-button" onClick={clearSelection}>Azzera</button>
              </div>
              <div className="bulk-controls">
                <select value={bulkCategoryId} onChange={(event) => setBulkCategoryId(event.target.value)}>
                  <option value="">Sposta in...</option>
                  {categories.map((category) => <option key={category.id} value={category.id}>{category.label}</option>)}
                </select>
                <button type="button" className="primary-button" disabled={bulkUpdating || !bulkCategoryId} onClick={handleBulkUpdate}>
                  {bulkUpdating ? "Aggiorno..." : "Aggiorna categoria"}
                </button>
              </div>
              {bulkError && <p className="form-error">{bulkError}</p>}
            </div>
          )}

          {error && <p className="form-error">{error}</p>}
          {loading ? (
            <SkeletonList rows={8} label="Carico transazioni…" />
          ) : filteredTransactions.length ? (
            <div className="table-scroll transactions-main-scroll">
              <table className="transactions-main-table">
                <thead>
                  <tr>
                    <th><input type="checkbox" checked={filteredTransactions.length > 0 && selectedIds.length === filteredTransactions.length} onChange={(event) => toggleAll(event.target.checked)} /></th>
                    <th>Data</th>
                    <th>Merchant</th>
                    <th>Categoria</th>
                    <th>Tipo</th>
                    <th>Importo</th>
                    <th>Tag</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  {filteredTransactions.map((tx) => (
                    <tr key={tx.id}>
                      <td><input type="checkbox" checked={selectedSet.has(tx.id)} onChange={(event) => toggleSelected(tx.id, event.target.checked)} /></td>
                      <td>{tx.date}</td>
                      <td>
                        <strong>{tx.merchant_clean || "—"}</strong>
                        {showMerchantRaw && <small>{tx.merchant_raw || "—"}</small>}
                      </td>
                      <td>{tx.category_label}</td>
                      <td>{typeLabels[tx.transaction_type] ?? tx.transaction_type}</td>
                      <td className={tx.amount >= 0 ? "positive" : "negative"}>{formatCurrency(tx.amount)}</td>
                      <td>{tx.tags.length ? tx.tags.join(", ") : "—"}</td>
                      <td><button type="button" onClick={() => handleDelete(tx)}>Elimina</button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="summary-empty">Nessuna transazione con questi filtri.</p>
          )}
        </section>
      )}

      {activeTab === "merchants" && (
        <section className="card merchant-corrections-card">
          <header>
            <div>
              <p className="section-label">Correzioni</p>
              <h3>Merchant raggruppati per categoria</h3>
            </div>
            <select value={categoryFilter} onChange={(event) => handleCategoryFilterChange(event.target.value)}>
              <option value="">Scegli categoria...</option>
              {categories.map((category) => <option key={category.id} value={category.id}>{category.label}</option>)}
            </select>
          </header>
          {categoryMerchantsError && <p className="form-error">{categoryMerchantsError}</p>}
          {reassignError && <p className="form-error">{reassignError}</p>}
          {!categoryFilter ? (
            <p className="summary-empty">Scegli una categoria per vedere merchant, importi e riassegnazioni.</p>
          ) : categoryMerchantsLoading ? (
            <SkeletonList rows={5} label="Carico merchant…" />
          ) : categoryMerchants.length ? (
            <div className="table-scroll merchant-table-scroll">
              <table>
                <thead>
                  <tr><th>Merchant</th><th>Totale</th><th>Transazioni</th><th>Sposta merchant</th></tr>
                </thead>
                <tbody>
                  {categoryMerchants.map((merchant) => (
                    <tr key={merchant.merchant_clean}>
                      <td>
                        <strong>{merchant.merchant_clean || "—"}</strong>
                        {showMerchantRaw && <small>{merchant.merchant_raw_samples.join(", ") || "—"}</small>}
                      </td>
                      <td>{formatCurrency(Math.abs(merchant.amount_sum))}</td>
                      <td>{merchant.transactions_count}</td>
                      <td>
                        <div className="merchant-actions">
                          <select value={reassignSelections[merchant.merchant_clean] ?? ""} onChange={(event) => onReassignSelectionChange(merchant.merchant_clean, event.target.value)} disabled={reassigningMerchant === merchant.merchant_clean}>
                            <option value="">Sposta in...</option>
                            {categories.map((category) => <option key={category.id} value={category.id}>{category.label}</option>)}
                          </select>
                          <button type="button" disabled={!reassignSelections[merchant.merchant_clean] || reassigningMerchant === merchant.merchant_clean} onClick={() => void handleMerchantReassign(merchant.merchant_clean)}>
                            {reassigningMerchant === merchant.merchant_clean ? "Salvo..." : "Salva"}
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="summary-empty">Nessun merchant per questa categoria.</p>
          )}
        </section>
      )}

      {activeTab === "import" && (
        <section className="card data-quality transactions-import-card">
          <header>
            <div>
              <p className="section-label">Data quality</p>
              <h3>Ultimo import</h3>
            </div>
          </header>
          {importData ? (
            <>
              <div className="metrics small">
                <div><span className="metric-label">Transazioni</span><span className="metric-value">{importData.total_transactions}</span></div>
                <div><span className="metric-label">Merchant leggibili</span><span className="metric-value">{importData.readable_merchants}</span></div>
                <div><span className="metric-label">Readability</span><span className="metric-value">{Math.round(importData.readable_ratio * 100)}%</span></div>
              </div>
              <div className="links">
                {importData.report_url && <a className="link-button" href={resolveAssetUrl(importData.report_url)} target="_blank" rel="noopener noreferrer">Apri report HTML</a>}
                {importData.csv_url && <a className="link-button" href={resolveAssetUrl(importData.csv_url)} target="_blank" rel="noopener noreferrer">Scarica CSV pulito</a>}
              </div>
            </>
          ) : (
            <p className="summary-empty">Nessun import in questa sessione. Usa + Importa nella barra laterale.</p>
          )}
        </section>
      )}
      <UndoToast {...undoToast} />
    </section>
  );
};

export default TransactionsPage;
