import React, { useMemo, useState } from "react";
import type { BehaviorInsightsResponse } from "../api";
import { fetchBehaviorInsights } from "../api";

type BehaviorInsightsPanelProps = {
  apiBaseUrl: string;
};

const MONTH_LABELS = [
  "Gennaio",
  "Febbraio",
  "Marzo",
  "Aprile",
  "Maggio",
  "Giugno",
  "Luglio",
  "Agosto",
  "Settembre",
  "Ottobre",
  "Novembre",
  "Dicembre",
];

const formatCurrency = (value: number) =>
  value.toLocaleString("it-IT", {
    style: "currency",
    currency: "EUR",
    maximumFractionDigits: 0,
  });

const BehaviorInsightsPanel: React.FC<BehaviorInsightsPanelProps> = ({ apiBaseUrl }) => {
  const now = useMemo(() => new Date(), []);
  const [year, setYear] = useState(now.getFullYear());
  const [month, setMonth] = useState(now.getMonth() + 1);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<BehaviorInsightsResponse | null>(null);

  const handleGenerate = async () => {
    setLoading(true);
    setError(null);
    try {
      const payload = await fetchBehaviorInsights(apiBaseUrl, year, month);
      setData(payload);
    } catch (err) {
      setError((err as Error).message);
      setData(null);
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    void handleGenerate();
  };

  const featureMetrics = useMemo(() => {
    if (!data) return [];
    const { features } = data;
    return [
      {
        label: "Spesa totale",
        value: formatCurrency(Math.abs(features.total_expenses)),
      },
      {
        label: "Entrate totali",
        value: formatCurrency(features.total_income),
      },
      {
        label: "Netto",
        value: formatCurrency(features.net),
      },
      {
        label: "Essenziali",
        value: formatCurrency(Math.abs(features.buckets.essentials_spent)),
      },
      {
        label: "Discrezionale",
        value: formatCurrency(Math.abs(features.buckets.discretionary_spent)),
      },
      {
        label: "Crescita",
        value: formatCurrency(Math.abs(features.buckets.growth_spent)),
      },
    ];
  }, [data]);

  return (
    <section className="card behavior-panel">
      <header className="behavior-panel-header">
        <div>
          <p className="section-label">Insight comportamentali</p>
          <h2>Capisci come stai spendendo questo mese</h2>
        </div>
        <form className="behavior-controls" onSubmit={handleSubmit}>
          <label>
            Anno
            <input
              type="number"
              min="2000"
              max="2100"
              value={year}
              onChange={(event) => {
                const nextYear = parseInt(event.target.value, 10);
                setYear(Number.isNaN(nextYear) ? year : nextYear);
              }}
            />
          </label>
          <label>
            Mese
            <select value={month} onChange={(event) => setMonth(Number(event.target.value))}>
              {MONTH_LABELS.map((label, index) => (
                <option key={label} value={index + 1}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <button type="submit" disabled={loading}>
            {loading ? "Sto generando..." : "Genera insight"}
          </button>
        </form>
      </header>

      {error && <div className="error">{error}</div>}

      {loading && <p>Sto generando gli insight...</p>}

      {data && !loading && (
        <div className="behavior-content">
          <div className="behavior-metrics">
            {featureMetrics.map((item) => (
              <div key={item.label} className="behavior-metric">
                <p className="metric-label">{item.label}</p>
                <p className="metric-value">{item.value}</p>
              </div>
            ))}
          </div>

          <div className="behavior-insights-grid">
            <article className="behavior-card">
              <h3>Sintesi del mese</h3>
              <p>{data.insights.summary || "Nessuna sintesi disponibile."}</p>
            </article>

            <article className="behavior-card">
              <h3>Pattern che emergono</h3>
              {data.insights.patterns.length ? (
                <ul>
                  {data.insights.patterns.map((pattern, index) => (
                    <li key={`${pattern}-${index}`}>{pattern}</li>
                  ))}
                </ul>
              ) : (
                <p>Nessun pattern rilevato.</p>
              )}
            </article>

            <article className="behavior-card">
              <h3>3 cose che puoi fare il prossimo mese</h3>
              {data.insights.suggestions.length ? (
                <ol>
                  {data.insights.suggestions.map((suggestion, index) => (
                    <li key={`${suggestion}-${index}`}>{suggestion}</li>
                  ))}
                </ol>
              ) : (
                <p>Nessuna azione suggerita.</p>
              )}
            </article>
          </div>
        </div>
      )}
    </section>
  );
};

export default BehaviorInsightsPanel;
