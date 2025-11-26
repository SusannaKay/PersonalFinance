import React from "react";

type DashboardHeaderProps = {
  selectedYear: number;
  selectedMonth: number;
  monthOptions: string[];
  isLoading: boolean;
  error?: string | null;
  onYearChange: (event: React.ChangeEvent<HTMLInputElement>) => void;
  onMonthChange: (event: React.ChangeEvent<HTMLSelectElement>) => void;
  onReload: () => void;
};

const DashboardHeader: React.FC<DashboardHeaderProps> = ({
  selectedYear,
  selectedMonth,
  monthOptions,
  isLoading,
  error,
  onYearChange,
  onMonthChange,
  onReload,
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
    </div>
    {error && <p className="error-message">{error}</p>}
  </section>
);

export default DashboardHeader;
