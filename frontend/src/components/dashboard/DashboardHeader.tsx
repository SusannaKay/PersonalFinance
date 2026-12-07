import React from "react";

type DashboardHeaderProps = {
  title?: string;
  selectedYear: number;
  selectedMonth: number;
  yearOptions: number[];
  monthOptions: string[];
  error?: string | null;
  onYearChange: (event: React.ChangeEvent<HTMLSelectElement>) => void;
  onMonthChange: (event: React.ChangeEvent<HTMLSelectElement>) => void;
};

const DashboardHeader: React.FC<DashboardHeaderProps> = ({
  title = "Dashboard",
  selectedYear,
  selectedMonth,
  yearOptions,
  monthOptions,
  error,
  onYearChange,
  onMonthChange,
}) => (
  <section id="section-dashboard" className="dashboard-header compact">
    <div className="dashboard-header__left">
      <p className="section-label">{title}</p>
    </div>
    <div className="dashboard-header__controls">
      <div className="field-group">
        <label htmlFor="year-select">Anno</label>
        <select id="year-select" value={selectedYear} onChange={onYearChange}>
          {(yearOptions.length ? yearOptions : [selectedYear]).map((year) => (
            <option key={year} value={year}>
              {year}
            </option>
          ))}
        </select>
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
    </div>
    {error && <p className="error-message">{error}</p>}
  </section>
);

export default DashboardHeader;
