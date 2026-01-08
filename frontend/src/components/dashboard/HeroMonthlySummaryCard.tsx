import React from "react";
import { formatCurrency, formatPercentage } from "../../utils/formatting";
import { DailyExpensesBarChart } from "./DailyExpensesBarChart";

type DailyExpense = {
  date: string;
  amount: number;
};

type HeroMonthlySummaryCardProps = {
  periodLabel: string;
  totalIncome: number;
  incomeBudget: number;
  totalExpenses: number;
  expenseBudget: number;
  netAmount: number;
  totalNetWorth: number;
  dailyExpenses?: DailyExpense[];
  onViewTransactions?: () => void;
};

const HeroMonthlySummaryCard: React.FC<HeroMonthlySummaryCardProps> = ({
  periodLabel,
  totalIncome,
  incomeBudget,
  totalExpenses,
  expenseBudget,
  netAmount,
  totalNetWorth,
  dailyExpenses,
  onViewTransactions,
}) => {
  const statusLabel = netAmount >= 0 ? "Avanzo" : "Deficit";
  const budgetRatio = expenseBudget > 0 ? totalExpenses / expenseBudget : 0;
  const progressLabel =
    expenseBudget > 0
      ? `${formatPercentage(budgetRatio, 0)} del budget usato`
      : "Budget non impostato";
  const progressWidth = Math.min(Math.max(budgetRatio, 0), 1) * 100;
  const monthMessage =
    netAmount < 0
      ? "Mese impegnativo: stai spendendo più di quanto entra."
      : "Buon andamento: stai spendendo meno di quanto entra.";
  const handleViewTransactions = onViewTransactions ?? (() => {});

  const kpiItems = [
    {
      label: "Entrate",
      value: formatCurrency(totalIncome),
      helper:
        incomeBudget > 0 ? `Budget entrate ${formatCurrency(incomeBudget)}` : undefined,
    },
    {
      label: "Spese",
      value: formatCurrency(totalExpenses),
      helper:
        expenseBudget > 0 ? `Budget spese ${formatCurrency(expenseBudget)}` : undefined,
    },
    {
      label: "Budget",
      value: formatCurrency(expenseBudget),
    },
  ];

  const hasDailyExpenses = Boolean(dailyExpenses && dailyExpenses.length);

  // Hero card con netto e KPI mese.
  return (
    <section className="card hero-summary-card" id="section-summary">
      <div className="hero-top-row">
        <div className="hero-period-label">{periodLabel}</div>
        <span
          className={`hero-status-pill ${
            netAmount >= 0 ? "hero-status-pill--positive" : "hero-status-pill--negative"
          }`}
        >
          {statusLabel}
        </span>
      </div>
      <div>
        <p className="hero-net-label">Netto mese</p>
        <p className="hero-net-amount">{formatCurrency(netAmount)}</p>
      </div>
      <div className="hero-kpi-grid">
        {kpiItems.map((item) => (
          <div key={item.label} className="hero-kpi">
            <p className="hero-kpi-label">{item.label}</p>
            <p className="hero-kpi-value">{item.value}</p>
            {item.helper && <small>{item.helper}</small>}
          </div>
        ))}
      </div>
      <div className="hero-progress">
        <div className="hero-progress-bar" aria-hidden>
          <div
            className="hero-progress-fill"
            style={{ width: `${progressWidth}%` }}
          />
        </div>
        <span className="hero-progress-label">{progressLabel}</span>
      </div>
      <p className="hero-message">{monthMessage}</p>
      <div className="hero-actions">
        <button className="ghost-button" type="button" onClick={handleViewTransactions}>
          Vedi transazioni
        </button>
      </div>
      <p className="hero-net-worth">
        Patrimonio netto attuale: {formatCurrency(totalNetWorth)}
      </p>
      {hasDailyExpenses ? (
        <div className="hero-summary__chart">
          <h3 className="hero-summary__chart-title">Andamento spese giornaliere</h3>
          <DailyExpensesBarChart data={dailyExpenses} />
        </div>
      ) : null}
    </section>
  );
};

export default HeroMonthlySummaryCard;
