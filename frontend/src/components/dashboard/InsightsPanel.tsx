import React from "react";
import InsightDashboard from "../InsightDashboard";

export type InsightsPanelProps = {
  apiBaseUrl: string;
  year: number;
  month: number;
  onOpenUploadDialog?: () => void;
};

const InsightsPanel: React.FC<InsightsPanelProps> = ({
  apiBaseUrl,
  year,
  month,
  onOpenUploadDialog,
}) => (
  <div className="dashboard-column dashboard-column--secondary">
    <section id="section-insight-dashboard">
      <InsightDashboard
        apiBaseUrl={apiBaseUrl}
        year={year}
        month={month}
        onOpenUploadDialog={onOpenUploadDialog}
      />
    </section>
  </div>
);

export default InsightsPanel;
