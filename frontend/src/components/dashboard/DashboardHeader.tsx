import React from "react";

type DashboardHeaderProps = {
  selectedYear: number;
  selectedMonth: number;
  monthOptions: string[];
  isLoading: boolean;
  error?: string | null;
  syncLoading?: boolean;
  syncStatus?: string | null;
  syncMessage?: string | null;
  syncError?: string | null;
  onYearChange: (event: React.ChangeEvent<HTMLInputElement>) => void;
  onMonthChange: (event: React.ChangeEvent<HTMLSelectElement>) => void;
  onReload: () => void;
  onSync?: () => void;
};

const DashboardHeader: React.FC<DashboardHeaderProps> = ({
  selectedYear,
  selectedMonth,
  monthOptions,
  isLoading,
  error,
  syncLoading,
  syncStatus,
  syncMessage,
  syncError,
  onYearChange,
  onMonthChange,
  onReload,
  onSync,
}) => (
  <section id="section-dashboard" className="dashboard-header compact">
    <div className="dashboard-header__left">
      <p className="section-label">Dashboard</p>
    </div>
    <div className="dashboard-header__controls">
      <div className="field-group">
        <label htmlFor="year-select">Anno</label>
        <input
          id="year-select"
          type="number"
          value={selectedYear}
          onChange={onYearChange}
        />
      </div>
      <div className="field-group">
        <label htmlFor="month-select">Mese</label>
        <select id="month-select" value={selectedMonth} onChange={onMonthChange}>
          {monthOptions.map((label, index) => (
            <option key={label} value={index + 1}>
              {label}
            </option>
          ))}
        </select>
      </div>
      <button
        type="button"
        className="primary-button"
        onClick={onReload}
        disabled={isLoading}
      >
        {isLoading ? "Caricamento..." : "Carica riepilogo"}
      </button>
      {onSync && (
        <button
          type="button"
          className="ghost-button"
          onClick={onSync}
          disabled={syncLoading}
        >
          {syncLoading ? "Sync in corso..." : "Sync Brain"}
        </button>
      )}
    </div>
    {syncStatus && (
      <p className="sync-status-line">Ultimo sync: {syncStatus}</p>
    )}
    {syncMessage && <p className="sync-status-line">{syncMessage}</p>}
    {error && <p className="error-message">{error}</p>}
    {syncError && <p className="error-message">{syncError}</p>}
  </section>
);

export default DashboardHeader;
