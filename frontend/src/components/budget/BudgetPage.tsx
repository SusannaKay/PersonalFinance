import React, { useEffect, useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  fetchCategoryMonthlyTrend,
  fetchCategoryTransactions,
  fetchMonthlyBudgets,
} from "../../api";
import type {
  BudgetRow,
  CategoryBudgetRow,
  CategoryMerchant,
  CategoryMonthlyTrend,
  CategoryTransaction,
  MonthlyCategorySummary,
} from "../../api";
import { formatCurrency, formatPercentage } from "../../utils/formatting";
import { SkeletonBlock, SkeletonList } from "../common/Skeleton";

type BudgetPageProps = {
  apiBaseUrl: string;
  year: number;
  month: number;
  incomeRows: BudgetRow[];
  expenseRows: BudgetRow[];
  selectedCategory: MonthlyCategorySummary | null;
  merchants: CategoryMerchant[];
  merchantsLoading: boolean;
  merchantsError: string | null;
  onSelectCategory: (categoryId: string) => void;
  onOpenTransactions: (categoryId: string) => void;
};

const MONTH_LABELS = ["G", "F", "M", "A", "M", "G", "L", "A", "S", "O", "N", "D"];

const CATEGORY_ACCENTS = [
  "#8b5cf6",
  "#2dd4bf",
  "#fb923c",
  "#e879f9",
  "#facc15",
  "#ef4444",
  "#38bdf8",
  "#a78bfa",
  "#22c55e",
  "#f97316",
];

const CATEGORY_ICONS: Record<string, string> = {
  housing: "⌂",
  groceries: "☕",
  food: "🍽",
  entertainment: "✦",
  personal: "♙",
  gifts: "◇",
  health: "♡",
  transport: "▤",
  utilities: "♢",
  subscriptions: "↻",
  travel: "✈",
  income: "+",
  salary: "€",
  savings: "◌",
  unknown: "?",
};

const monthName = (month: number) =>
  new Date(2026, month - 1, 1).toLocaleDateString("it-IT", { month: "long" });

const accentForRow = (index: number) => CATEGORY_ACCENTS[index % CATEGORY_ACCENTS.length];

type DetailResult = {
  key: string;
  categoryId: string;
  trend: CategoryMonthlyTrend | null;
  transactions: CategoryTransaction[];
  budget: CategoryBudgetRow | null;
  error: string | null;
};

const NO_TRANSACTIONS: CategoryTransaction[] = [];

const describeArc = (cx: number, cy: number, radius: number, startAngle: number, endAngle: number) => {
  const toPoint = (angle: number) => {
    const radians = ((angle - 90) * Math.PI) / 180;
    return {
      x: cx + radius * Math.cos(radians),
      y: cy + radius * Math.sin(radians),
    };
  };
  const start = toPoint(startAngle);
  const end = toPoint(endAngle);
  const largeArcFlag = Math.abs(endAngle - startAngle) <= 180 ? "0" : "1";
  const sweepFlag = endAngle > startAngle ? "1" : "0";
  return `M ${start.x.toFixed(3)} ${start.y.toFixed(3)} A ${radius} ${radius} 0 ${largeArcFlag} ${sweepFlag} ${end.x.toFixed(3)} ${end.y.toFixed(3)}`;
};

const iconForRow = (row: BudgetRow) => {
  const id = row.category_id.toLowerCase();
  return CATEGORY_ICONS[id] ?? row.label.trim().slice(0, 1).toUpperCase();
};

type BudgetTrendTooltipProps = {
  active?: boolean;
  label?: string;
  payload?: Array<{
    value?: number | string;
    payload?: {
      monthLabel?: string;
      value?: number | string;
    };
  }>;
};

const BudgetTrendTooltip = ({ active, label, payload }: BudgetTrendTooltipProps) => {
  if (!active || !payload?.length) return null;
  const point = payload[0]?.payload;
  const value = Number(point?.value ?? payload[0]?.value ?? 0);
  const tooltipLabel = point?.monthLabel ?? label;
  return (
    <div className="budget-mc-chart-tooltip">
      <strong>{tooltipLabel}</strong>
      <span>Speso: {formatCurrency(value)}</span>
    </div>
  );
};

const BudgetPage: React.FC<BudgetPageProps> = ({
  apiBaseUrl,
  year,
  month,
  incomeRows,
  expenseRows,
  selectedCategory,
  merchants,
  merchantsLoading,
  merchantsError,
  onSelectCategory,
  onOpenTransactions,
}) => {
  const [mode, setMode] = useState<"expense" | "income">("expense");
  const [detailMonth, setDetailMonth] = useState(month);
  const [detailResult, setDetailResult] = useState<DetailResult | null>(null);

  const rows = mode === "expense" ? expenseRows : incomeRows;
  const selectedRow = useMemo(
    () => rows.find((row) => row.category_id === selectedCategory?.category_id) ?? rows[0] ?? null,
    [rows, selectedCategory]
  );
  const selectedCategoryId = selectedRow?.category_id ?? null;

  // Cambiando mese o categoria, il dettaglio torna al mese selezionato
  // (aggiornamento durante il render invece che in un effetto).
  const detailResetKey = `${month}:${selectedCategoryId ?? ""}`;
  const [lastDetailResetKey, setLastDetailResetKey] = useState(detailResetKey);
  if (lastDetailResetKey !== detailResetKey) {
    setLastDetailResetKey(detailResetKey);
    setDetailMonth(month);
  }

  // Lo stato del dettaglio arriva solo dalla risposta della richiesta; il
  // caricamento si deduce confrontando la chiave richiesta con quella ricevuta.
  const detailRequestKey = selectedCategoryId ? `${selectedCategoryId}:${year}:${detailMonth}` : null;
  useEffect(() => {
    if (!selectedCategoryId || !detailRequestKey) return;
    let ignore = false;
    Promise.all([
      fetchCategoryMonthlyTrend(apiBaseUrl, selectedCategoryId, year),
      fetchCategoryTransactions(apiBaseUrl, year, detailMonth, selectedCategoryId),
      fetchMonthlyBudgets(apiBaseUrl, year, detailMonth),
    ])
      .then(([nextTrend, nextTransactions, nextBudgets]) => {
        if (ignore) return;
        setDetailResult({
          key: detailRequestKey,
          categoryId: selectedCategoryId,
          trend: nextTrend,
          transactions: nextTransactions.transactions,
          budget: nextBudgets.find((row) => row.category_id === selectedCategoryId) ?? null,
          error: null,
        });
      })
      .catch((err) => {
        if (ignore) return;
        setDetailResult({
          key: detailRequestKey,
          categoryId: selectedCategoryId,
          trend: null,
          transactions: [],
          budget: null,
          error: err instanceof Error ? err.message : "Impossibile caricare il dettaglio budget",
        });
      });
    return () => {
      ignore = true;
    };
  }, [apiBaseUrl, detailMonth, detailRequestKey, selectedCategoryId, year]);

  // Durante il caricamento restano visibili i dati precedenti della stessa categoria.
  const shownDetail = detailResult && detailResult.categoryId === selectedCategoryId ? detailResult : null;
  const detailLoading = detailRequestKey !== null && detailResult?.key !== detailRequestKey;
  const trend = shownDetail?.trend ?? null;
  const transactions = shownDetail?.transactions ?? NO_TRANSACTIONS;
  const detailBudget = shownDetail?.budget ?? null;
  const trendError = detailLoading ? null : shownDetail?.error ?? null;
  const transactionsError = trendError;

  const sortedRows = useMemo(
    () => [...rows].sort((a, b) => {
      const aBudget = a.budget ?? 0;
      const bBudget = b.budget ?? 0;
      return bBudget - aBudget || b.actual - a.actual || a.label.localeCompare(b.label);
    }),
    [rows]
  );

  const totalActual = rows.reduce((sum, row) => sum + row.actual, 0);
  const totalBudget = rows.reduce((sum, row) => sum + (row.budget ?? 0), 0);
  const remainingTotal = totalBudget - totalActual;
  const selectedAccent = selectedRow
    ? accentForRow(Math.max(sortedRows.findIndex((row) => row.category_id === selectedRow.category_id), 0))
    : "#fb923c";
  const arcSegments = useMemo(() => {
    const startAngle = -112;
    const sweepAngle = 224;
    const denominator = totalBudget > 0 ? totalBudget : totalActual;
    let remainingSpent = Math.min(Math.max(totalActual, 0), denominator || 0);
    let cursor = startAngle;
    const segments: { id: string; label: string; amount: number; color: string; path: string }[] = [];
    // Ciclo esplicito: niente variabili esterne riassegnate dentro le callback.
    for (const [index, row] of sortedRows.entries()) {
      const amount = Math.max(row.actual, 0);
      if (amount <= 0 || denominator <= 0 || remainingSpent <= 0) continue;
      const visibleAmount = Math.min(amount, remainingSpent);
      remainingSpent -= visibleAmount;
      const segmentSweep = (visibleAmount / denominator) * sweepAngle;
      const path = describeArc(160, 134, 112, cursor, cursor + segmentSweep);
      cursor += segmentSweep;
      if (path) {
        segments.push({ id: row.category_id, label: row.label, amount, color: accentForRow(index), path });
      }
    }
    const remainingSweep = Math.max(0, sweepAngle - (cursor - startAngle));
    return {
      segments,
      remainingPath: remainingSweep > 0.01 ? describeArc(160, 134, 112, cursor, startAngle + sweepAngle) : null,
      trackPath: describeArc(160, 134, 112, startAngle, startAngle + sweepAngle),
    };
  }, [sortedRows, totalActual, totalBudget]);

  const chartData = useMemo(() => {
    const budgetLimit = selectedRow?.budget ?? null;
    return (trend?.points ?? []).map((point) => ({
      monthLabel: MONTH_LABELS[point.month - 1] ?? String(point.month),
      value: Math.abs(point.amount),
      limit: budgetLimit,
      month: point.month,
      isSelectedMonth: point.month === detailMonth,
    }));
  }, [detailMonth, selectedRow?.budget, trend]);

  const annualTotal = chartData.reduce((sum, point) => sum + point.value, 0);
  const populatedMonths = chartData.filter((point) => point.value > 0).length;
  const annualAverage = populatedMonths > 0 ? annualTotal / populatedMonths : 0;
  const selectedTrendPoint = chartData.find((point) => point.month === detailMonth);
  const detailActual = detailBudget?.actual ?? selectedTrendPoint?.value ?? selectedRow?.actual ?? 0;
  const detailBudgetAmount = detailBudget?.budget ?? (detailMonth === month ? selectedRow?.budget ?? null : null);
  const detailDifference = detailBudgetAmount === null ? null : detailBudgetAmount - detailActual;
  const detailCompletion = detailBudgetAmount && detailBudgetAmount > 0 ? detailActual / detailBudgetAmount : null;
  const detailStatus = detailCompletion === null
    ? "unset"
    : detailCompletion >= 1
      ? "over"
      : detailCompletion >= 0.85
        ? "watch"
        : "ok";
  const carryover = detailDifference;
  const transactionPreview = [...transactions].sort((a, b) => b.date.localeCompare(a.date)).slice(0, 8);

  const handleSelect = (categoryId: string) => {
    onSelectCategory(categoryId);
  };

  return (
    <section className="page-section budget-workspace budget-workspace--moneycoach" id="section-budget">
      <div className="budget-mode-toggle" role="tablist" aria-label="Tipo budget">
        <button type="button" className={mode === "expense" ? "active" : ""} onClick={() => setMode("expense")}>Spese</button>
        <button type="button" className={mode === "income" ? "active" : ""} onClick={() => setMode("income")}>Entrate</button>
      </div>

      <div className="budget-mc-layout">
        <aside className="budget-mc-sidebar" aria-label="Categorie budget">
          <section className="budget-mc-overview-card">
            <div className="budget-mc-arc">
              <svg className="budget-mc-arc-svg" viewBox="0 0 320 180" role="img" aria-label={`Spesa per categoria: ${formatCurrency(totalActual)} su ${formatCurrency(totalBudget)}`}>
                <path className="budget-mc-arc-track" d={arcSegments.trackPath} />
                {arcSegments.remainingPath && <path className="budget-mc-arc-remaining" d={arcSegments.remainingPath} />}
                {arcSegments.segments.map((segment) => (
                  <path
                    key={segment.id}
                    className="budget-mc-arc-segment"
                    d={segment.path}
                    stroke={segment.color}
                  >
                    <title>{segment.label}: {formatCurrency(segment.amount)}</title>
                  </path>
                ))}
              </svg>
              <div className="budget-mc-arc-center">
                <span>{monthName(month)} {year}</span>
                <strong>{formatCurrency(Math.max(remainingTotal, 0))}</strong>
                <small>rimanenti</small>
              </div>
            </div>
            <p className="budget-mc-total-line">{formatCurrency(totalActual)} / {formatCurrency(totalBudget)}</p>
          </section>

          <header className="budget-mc-list-header">
            <span>Categoria</span>
            <span>Speso</span>
            <span>Budget</span>
          </header>

          <div className="budget-mc-category-list">
            {sortedRows.length ? sortedRows.map((row, index) => {
              const isSelected = selectedRow?.category_id === row.category_id;
              const completion = row.completion ?? 0;
              const accent = accentForRow(index);
              return (
                <button
                  type="button"
                  key={row.category_id}
                  className={`budget-mc-category-row${isSelected ? " selected" : ""}`}
                  style={{ "--category-accent": accent } as React.CSSProperties}
                  onClick={() => handleSelect(row.category_id)}
                >
                  <span className="budget-mc-category-icon">{iconForRow(row)}</span>
                  <span className="budget-mc-category-name">
                    <strong>{row.label}</strong>
                    <small>{row.budget === null ? "Budget non impostato" : formatPercentage(completion, 0)}</small>
                  </span>
                  <span className="budget-mc-category-spent">{formatCurrency(row.actual)}</span>
                  <span className="budget-mc-category-budget">
                    <i><b style={{ width: `${Math.min(Math.max(completion, 0), 1) * 100}%` }} /></i>
                    {row.budget === null ? "—" : formatCurrency(row.budget)}
                  </span>
                </button>
              );
            }) : <p className="summary-empty">Nessuna categoria per questo mese.</p>}
          </div>
        </aside>

        <section className="budget-mc-detail" aria-label="Dettagli budget categoria">
          {selectedRow ? (
            <>
              <article className="budget-mc-detail-card" style={{ "--category-accent": selectedAccent } as React.CSSProperties}>
                <header>
                  <div className="budget-mc-detail-title">
                    <span className="budget-mc-category-icon">{iconForRow(selectedRow)}</span>
                    <div>
                      <h2>{selectedRow.label}</h2>
                      <p>{monthName(detailMonth)} {year}</p>
                    </div>
                  </div>
                  <strong>{formatCurrency(detailActual)}</strong>
                </header>
                <div className="budget-mc-status-pill budget-mc-status-pill--orange">
                  {detailBudgetAmount === null ? "Budget non impostato" : detailStatus === "over" ? "Oltre limite" : "In esecuzione"}
                </div>
                <div className="budget-mc-progress">
                  <span style={{ width: `${Math.min(Math.max(detailCompletion ?? 0, 0), 1) * 100}%` }} />
                </div>
                <div className="budget-mc-progress-footer">
                  <strong>{detailDifference === null ? "—" : detailDifference >= 0 ? `${formatCurrency(detailDifference)} rimasti` : `${formatCurrency(Math.abs(detailDifference))} oltre`}</strong>
                  <span>{detailBudgetAmount === null ? "nessun limite" : `di ${formatCurrency(detailBudgetAmount)}`}</span>
                </div>
              </article>

              <article className="budget-mc-chart-card">
                <header>
                  <div>
                    <p className="section-label">Andamento annuale</p>
                    <h3>{selectedRow.label}</h3>
                  </div>
                  <span>Mese dettaglio: {monthName(detailMonth)}</span>
                </header>
                {trendError && <p className="form-error">{trendError}</p>}
                {detailLoading ? (
                  <SkeletonBlock height={260} label="Carico andamento…" />
                ) : chartData.length ? (
                  <ResponsiveContainer width="100%" height={260}>
                    <BarChart data={chartData} margin={{ top: 16, right: 16, bottom: 0, left: 0 }}>
                      <CartesianGrid vertical={false} stroke="rgba(255,255,255,0.12)" />
                      <XAxis dataKey="monthLabel" tickLine={false} axisLine={false} tick={{ fill: "#a3a3a3", fontWeight: 800 }} />
                      <YAxis tickLine={false} axisLine={false} tick={{ fill: "#a3a3a3" }} />
                      <Tooltip content={<BudgetTrendTooltip />} />
                      <Bar
                        dataKey="value"
                        radius={[10, 10, 0, 0]}
                        cursor="pointer"
                        onClick={(data: unknown) => {
                          const point = data as { month?: number | string };
                          const nextMonth = Number(point.month);
                          if (nextMonth >= 1 && nextMonth <= 12) setDetailMonth(nextMonth);
                        }}
                      >
                        {chartData.map((point) => (
                          <Cell
                            key={point.month}
                            fill={point.isSelectedMonth ? selectedAccent : "rgba(139, 92, 246, 0.58)"}
                            stroke={point.isSelectedMonth ? "#f8fafc" : "transparent"}
                            strokeWidth={point.isSelectedMonth ? 2 : 0}
                          />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                ) : (
                  <p className="summary-empty">Nessun andamento disponibile.</p>
                )}
              </article>

              <article className="budget-mc-carry-card">
                <div>
                  <h3>Riporto</h3>
                  <p>
                    {carryover === null
                      ? "Imposta un budget per calcolare il riporto."
                      : carryover >= 0
                        ? `${monthName(detailMonth)} è sotto il limite di ${formatCurrency(carryover)}.`
                        : `${monthName(detailMonth)} è sopra il limite di ${formatCurrency(Math.abs(carryover))}.`}
                  </p>
                  <small>Limite di {monthName(detailMonth)}</small>
                </div>
                <strong className={carryover !== null && carryover < 0 ? "negative" : "positive"}>
                  {carryover === null ? "—" : formatCurrency(carryover)}
                </strong>
              </article>

              <article className="budget-mc-metrics-card">
                <h3>Metriche annuali</h3>
                <div>
                  <span>Totale speso</span>
                  <strong>{formatCurrency(annualTotal)}</strong>
                </div>
                <div>
                  <span>Media</span>
                  <strong>{formatCurrency(annualAverage)}</strong>
                </div>
              </article>

              <article className="budget-mc-movements-card">
                <header>
                  <div>
                    <p className="section-label">Movimenti</p>
                    <h3>{selectedRow.label}</h3>
                    <small>{monthName(detailMonth)} {year}</small>
                  </div>
                  <button type="button" className="secondary-button" onClick={() => onOpenTransactions(selectedRow.category_id)}>
                    Apri archivio
                  </button>
                </header>
                {transactionsError && <p className="form-error">{transactionsError}</p>}
                {detailLoading ? (
                  <SkeletonList rows={5} label="Carico movimenti…" />
                ) : transactionPreview.length ? (
                  <div className="budget-mc-movement-list">
                    {transactionPreview.map((transaction) => (
                      <div key={transaction.id} className="budget-mc-movement-row">
                        <span className="budget-mc-category-icon">{iconForRow(selectedRow)}</span>
                        <span>
                          <strong>{transaction.merchant_clean || transaction.merchant_raw || selectedRow.label}</strong>
                          <small>{new Date(transaction.date).toLocaleDateString("it-IT", { day: "2-digit", month: "short" })}</small>
                        </span>
                        <strong>{formatCurrency(Math.abs(transaction.amount))}</strong>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="summary-empty">Nessun movimento per questa categoria nel mese selezionato.</p>
                )}
              </article>

              {merchants.length > 0 && (
                <article className="budget-mc-merchants-card">
                  <h3>Top merchant</h3>
                  {merchantsError && <p className="form-error">{merchantsError}</p>}
                  {merchantsLoading ? <SkeletonList rows={5} label="Carico merchant…" /> : merchants.slice(0, 5).map((merchant) => (
                    <div key={merchant.merchant_clean} className="budget-mc-movement-row">
                      <span>
                        <strong>{merchant.merchant_clean || "—"}</strong>
                        <small className="budget-mc-merchant-count">{merchant.transactions_count} transazioni</small>
                      </span>
                      <strong>{formatCurrency(Math.abs(merchant.amount_sum))}</strong>
                    </div>
                  ))}
                </article>
              )}
            </>
          ) : (
            <article className="budget-mc-detail-card"><p className="summary-empty">Seleziona una categoria per vedere dettaglio e grafico.</p></article>
          )}
        </section>
      </div>
    </section>
  );
};

export default BudgetPage;
