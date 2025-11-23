import React from "react";

type KpiCardProps = {
  label: string;
  value: string;
  subtitle?: string;
  accent?: string;
  infoIcon?: React.ReactNode;
};

const KpiCard: React.FC<KpiCardProps> = ({ label, value, subtitle, accent, infoIcon }) => (
  <article className="card kpi-card">
    <div className="kpi-indicator" style={{ backgroundColor: accent ?? "#e5e7eb" }} />
    <div className="kpi-header">
      <p className="kpi-label">{label}</p>
      {infoIcon}
    </div>
    <p className="kpi-value">{value}</p>
    {subtitle && <small>{subtitle}</small>}
  </article>
);

export default KpiCard;
