import React from "react";
import { formatCurrency } from "../../utils/formatting";
import InfoIcon from "../InfoIcon";
import CategoryTrendChart from "../CategoryTrendChart";
import QuickActionsPanel from "./QuickActionsPanel";
import type { CategoryInfo } from "../../api";

type CategoryMerchant = {
  merchant_clean: string;
  merchant_raw_samples: string[];
  amount_sum: number;
  transactions_count: number;
};

type CategoryTransaction = {
  id: number;
  merchant_clean: string;
  merchant_raw: string;
  date: string;
  amount: number;
  tags?: string[];
};

type MonthlyCategorySummary = {
  category_id: string;
  label: string;
  amount_sum: number;
};

type CleanResponse = {
  total_transactions: number;
  readable_merchants: number;
  readable_ratio: number;
  sample: Array<{
    merchant_clean: string | null;
    merchant_raw: string | null;
    date: string | null;
    amount: number | null;
    category: string | null;
  }>;
  category_summary: Array<{
    category: string;
    count: number;
    amount_sum: number;
  }>;
  report_url?: string | null;
  csv_url?: string | null;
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

export type BottomPanelProps = {
  apiBaseUrl: string;
  trendTitle: string;
  trendRows: BudgetRow[];
  trendType: "income" | "expense";
  setTrendType: React.Dispatch<React.SetStateAction<"income" | "expense">>;
  trendMax: number;
  chartLegendForRow: (row: BudgetRow) => string;
  transactionsHelperMessage: string;
  showMerchantRaw: boolean;
  setShowMerchantRaw: (value: boolean) => void;
  categoryTransactionsError: string | null;
  categoryTransactionsLoading: boolean;
  categoryTransactions: CategoryTransaction[];
  handleDeleteTransaction: (id: number) => void;
  selectedTransactionIds: number[];
  selectedTransactionSet: Set<number>;
  handleSelectAllTransactions: (selected: boolean) => void;
  toggleTransactionSelection: (txId: number, selected: boolean) => void;
  clearTransactionSelection: () => void;
  bulkCategoryId: string;
  setBulkCategoryId: (value: string) => void;
  bulkUpdating: boolean;
  bulkError: string | null;
  handleBulkCategoryUpdate: () => void;
  categories: CategoryInfo[];
  detailRef: React.RefObject<HTMLDivElement | null>;
  selectedCategory: MonthlyCategorySummary | null;
  categoryMerchants: CategoryMerchant[];
  categoryMerchantsLoading: boolean;
  categoryMerchantsError: string | null;
  reassignSelections: Record<string, string>;
  reassignError: string | null;
  reassigningMerchant: string | null;
  handleReassignSelectionChange: (merchant: string, categoryId: string) => void;
  handleReassign: (merchant: string) => void;
  deletingTransactionId: number | null;
  handleFileChange: (event: React.ChangeEvent<HTMLInputElement>) => void;
  handleSubmit: (event: React.FormEvent<HTMLFormElement>) => Promise<void>;
  files: File[];
  loading: boolean;
  error: string | null;
  data: CleanResponse | null;
  onQuickActionsOpenFeed?: () => void;
  onNavigateToSettings?: () => void;
};

const BottomPanel: React.FC<BottomPanelProps> = ({
  apiBaseUrl,
  trendTitle,
  trendRows,
  trendType,
  setTrendType,
  trendMax,
  chartLegendForRow,
  transactionsHelperMessage,
  showMerchantRaw,
  setShowMerchantRaw,
  categoryTransactionsError,
  categoryTransactionsLoading,
  categoryTransactions,
  handleDeleteTransaction,
  selectedTransactionIds,
  selectedTransactionSet,
  handleSelectAllTransactions,
  toggleTransactionSelection,
  clearTransactionSelection,
  bulkCategoryId,
  setBulkCategoryId,
  bulkUpdating,
  bulkError,
  handleBulkCategoryUpdate,
  categories,
  detailRef,
  selectedCategory,
  categoryMerchants,
  categoryMerchantsLoading,
  categoryMerchantsError,
  reassignSelections,
  reassignError,
  reassigningMerchant,
  handleReassignSelectionChange,
  handleReassign,
  deletingTransactionId,
  handleFileChange,
  handleSubmit,
  files,
  loading,
  error,
  data,
  onQuickActionsOpenFeed,
  onNavigateToSettings,
}) => (
  <div className="bottom-panel">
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
      onOpenTransactionsFeed={onQuickActionsOpenFeed}
      onNavigateToSettings={onNavigateToSettings}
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
    </section>

    <section className="card transactions-card">
      <header>
        <div>
          <p className="section-label">Transactions</p>
          <div className="title-with-info">
            <h3>Feed categoria</h3>
            <InfoIcon label={transactionsHelperMessage} />
          </div>
        </div>
        <div className="transactions-header-actions">
          <label className="toggle">
            <input
              type="checkbox"
              checked={showMerchantRaw}
              onChange={(event) => setShowMerchantRaw(event.target.checked)}
            />
            Mostra merchant raw
          </label>
          {onNavigateToSettings && (
            <button
              type="button"
              className="text-xs underline text-muted-foreground settings-link"
              onClick={onNavigateToSettings}
            >
              Gestisci categorie →
            </button>
          )}
        </div>
      </header>
      {categoryTransactionsError && <div className="error">{categoryTransactionsError}</div>}
      {categoryTransactionsLoading ? (
        <p>Caricamento transazioni...</p>
      ) : categoryTransactions.length ? (
        <ul className="transaction-feed">
          {categoryTransactions.slice(0, 6).map((tx) => (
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
                    {deletingTransactionId === tx.id ? "Eliminazione..." : "Elimina"}
                  </button>
                </div>
              </div>
            </li>
          ))}
        </ul>
      ) : (
        <p>Inizia selezionando una categoria o importa dati.</p>
      )}
    </section>

    <section id="section-transactions" className="card drilldown-card" ref={detailRef}>
      <header>
        <div>
          <p className="section-label">Dettaglio categoria</p>
          <div className="title-with-info">
            <h3>
              {selectedCategory ? `Focus: ${selectedCategory.label}` : "Seleziona una categoria"}
            </h3>
            <InfoIcon label="Gestisci merchant e transazioni della categoria selezionata." />
          </div>
        </div>
      </header>
      {selectedCategory && (
        <CategoryTrendChart
          apiBaseUrl={apiBaseUrl}
          categoryId={selectedCategory.category_id}
        />
      )}
      {categoryMerchantsError && <div className="error">{categoryMerchantsError}</div>}
      {reassignError && <div className="error">{reassignError}</div>}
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
                      <button
                        type="button"
                        className="ghost-button"
                        onClick={clearTransactionSelection}
                      >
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
                        checked={categoryTransactions.length > 0 &&
                          selectedTransactionIds.length === categoryTransactions.length}
                        onChange={(event) => handleSelectAllTransactions(event.target.checked)}
                      />
                    </th>
                    <th>Data</th>
                    <th>Merchant</th>
                    <th>Importo</th>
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
  </div>
);

export default BottomPanel;
