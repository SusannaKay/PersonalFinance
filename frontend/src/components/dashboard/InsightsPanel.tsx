import React from "react";
import BehaviorInsightsPanel from "../BehaviorInsightsPanel";
import InsightDashboard from "../InsightDashboard";
import InfoIcon from "../InfoIcon";

export type InsightsPanelProps = {
  highlightCards: { label: string; value: string; helper?: string }[];
  apiBaseUrl: string;
  year: number;
  month: number;
};

const InsightsPanel: React.FC<InsightsPanelProps> = ({
  highlightCards,
  apiBaseUrl,
  year,
  month,
}) => (
  <div className="dashboard-column dashboard-column--secondary">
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
      <BehaviorInsightsPanel apiBaseUrl={apiBaseUrl} year={year} month={month} />
    </section>

    <section id="section-insight-dashboard">
      <InsightDashboard apiBaseUrl={apiBaseUrl} year={year} month={month} />
    </section>
  </div>
);

export default InsightsPanel;
