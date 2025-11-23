import React from "react";
import KpiCard from "./KpiCard";

export type Kpi = {
  label: string;
  value: string;
  subtitle?: string;
  accent?: string;
  infoIcon?: React.ReactNode;
};

export interface KpiRowProps {
  income: Kpi;
  expenses: Kpi;
  savings: Kpi;
  netWorth: Kpi;
}

const KpiRow: React.FC<KpiRowProps> = ({ income, expenses, savings, netWorth }) => (
  <section className="kpi-grid">
    <KpiCard {...income} />
    <KpiCard {...expenses} />
    <KpiCard {...savings} />
    <KpiCard {...netWorth} />
  </section>
);

export default KpiRow;
