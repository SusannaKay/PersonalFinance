import React from "react";

type DashboardHeaderProps = {
  selectedYear: number;
  selectedMonth: number;
  monthLabel: string;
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
  monthLabel,
  monthOptions,
  isLoading,
  error,
  onYearChange,
  onMonthChange,
  onReload,
}) => (
  <section id="section-dashboard" className="card welcome-card">
    <div className="welcome-copy">
      <p className="welcome-eyebrow">Dashboard</p>
      <h1>Controlla budget e spese con una sola occhiata</h1>
      <p>
        Periodo selezionato: <strong>{monthLabel}</strong> {selectedYear}. Aggiorna i dati per sincronizzare nuove transazioni pulite.
      </p>
    </div>
    <form
      className="period-form"
      onSubmit={(event) => {
        event.preventDefault();
        onReload();
      }}
    >
      <label>
        Anno
        <input type="number" value={selectedYear} onChange={onYearChange} />
      </label>
      <label>
        Mese
        <select value={selectedMonth} onChange={onMonthChange}>
          {monthOptions.map((label, index) => (
            <option key={label} value={index + 1}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <button type="submit" disabled={isLoading}>
        {isLoading ? "Caricamento..." : "Carica riepilogo"}
      </button>
      {error && <span className="form-error">{error}</span>}
    </form>
  </section>
);

export default DashboardHeader;
