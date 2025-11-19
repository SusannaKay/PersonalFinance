import React, { useEffect, useMemo, useState } from "react";
import { fetchBehaviorInsightsExtended } from "../api";
import type { BehaviorInsightsExtended } from "../api";
import { formatCurrency, MONTH_LABELS } from "../utils/formatting";

type InsightDashboardProps = {
  apiBaseUrl: string;
};

type LocalRules = {
  reducePattern: string;
  protectPattern: string;
  experiment: string;
};

const DEFAULT_RULES: LocalRules = {
  reducePattern: "",
  protectPattern: "",
  experiment: "",
};

const formatNumber = (value: number) => value.toLocaleString("it-IT");

const getStorageKey = (year: number, month: number) => `insight-rules-${year}-${month}`;

const readStoredRules = (year: number, month: number): LocalRules => {
  if (typeof window === "undefined") {
    return { ...DEFAULT_RULES };
  }
  try {
    const stored = window.localStorage.getItem(getStorageKey(year, month));
    if (!stored) {
      return { ...DEFAULT_RULES };
    }
    const parsed = JSON.parse(stored) as Partial<LocalRules>;
    return {
      reducePattern: parsed.reducePattern ?? "",
      protectPattern: parsed.protectPattern ?? "",
      experiment: parsed.experiment ?? "",
    };
  } catch {
    return DEFAULT_RULES;
  }
};

const InsightDashboard: React.FC<InsightDashboardProps> = ({ apiBaseUrl }) => {
  const now = useMemo(() => new Date(), []);
  const [year, setYear] = useState(now.getFullYear());
  const [month, setMonth] = useState(now.getMonth() + 1);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<BehaviorInsightsExtended | null>(null);
  const [localRules, setLocalRules] = useState<LocalRules>(() =>
    readStoredRules(now.getFullYear(), now.getMonth() + 1)
  );

  useEffect(() => {
    setLocalRules(readStoredRules(year, month));
  }, [year, month]);

  useEffect(() => {
    if (typeof window === "undefined") return;
    try {
      window.localStorage.setItem(getStorageKey(year, month), JSON.stringify(localRules));
    } catch {
      // ignore storage errors
    }
  }, [localRules, year, month]);

  const currentMonthLabel = useMemo(
    () => `${MONTH_LABELS[month - 1] ?? month} ${year}`,
    [month, year]
  );

  const handleLoadDashboard = async () => {
    setLoading(true);
    setError(null);
    try {
      const payload = await fetchBehaviorInsightsExtended(apiBaseUrl, year, month);
      setData(payload);
    } catch (err) {
      setData(null);
      setError((err as Error).message || "Errore durante il caricamento della dashboard.");
    } finally {
      setLoading(false);
    }
  };

  const handleRulesChange =
    (field: keyof LocalRules) => (event: React.ChangeEvent<HTMLTextAreaElement>) => {
      const value = event.target.value;
      setLocalRules((prev) => ({
        ...prev,
        [field]: value,
      }));
    };

  const trendMonths = data?.trend.months ?? [];
  const aggregates = data?.trend.aggregates;

  const formatSignedCurrency = (value: number) => {
    if (value === 0) {
      return formatCurrency(0);
    }
    const formatted = formatCurrency(Math.abs(value));
    return value > 0 ? `+${formatted}` : `-${formatted}`;
  };

  return (
    <section className="card insight-dashboard">
      <header className="insight-dashboard-header">
        <div>
          <p className="section-label">Insight Dashboard</p>
          <h2>Dati comportamentali con contesto</h2>
          <p className="insight-subtitle">
            Seleziona un periodo per esplorare KPI, trend ed insight suggeriti dall&apos;AI.
          </p>
        </div>
        <div className="insight-controls">
          <label>
            Anno
            <input
              type="number"
              min={2000}
              max={2100}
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
          <button type="button" onClick={() => void handleLoadDashboard()} disabled={loading}>
            {loading ? "Sto caricando la dashboard..." : "Carica dashboard"}
          </button>
        </div>
      </header>

      {error && <div className="error">{error}</div>}

      {data && !loading ? (
        <div className="insight-sections">
          <section className="insight-section">
            <header>
              <h3>Panoramica mese · {currentMonthLabel}</h3>
            </header>
            <div className="insight-monthly-grid">
              <article className="insight-block">
                <h4>Indicatori principali</h4>
                <div className="insight-metric-grid">
                  <div>
                    <p className="metric-label">Spesa totale</p>
                    <p className="metric-value">
                      {formatCurrency(Math.abs(data.features.total_expenses))}
                    </p>
                  </div>
                  <div>
                    <p className="metric-label">Entrate totali</p>
                    <p className="metric-value">{formatCurrency(data.features.total_income)}</p>
                  </div>
                  <div>
                    <p className="metric-label">Netto</p>
                    <p
                      className={`metric-value ${
                        data.features.net >= 0 ? "positive" : "negative"
                      }`}
                    >
                      {formatCurrency(data.features.net)}
                    </p>
                  </div>
                </div>
              </article>
              <article className="insight-block">
                <h4>Bucket</h4>
                <div className="insight-metric-grid">
                  <div>
                    <p className="metric-label">Essenziali</p>
                    <p className="metric-value">
                      {formatCurrency(Math.abs(data.features.buckets.essentials_spent))}
                    </p>
                  </div>
                  <div>
                    <p className="metric-label">Discrezionale</p>
                    <p className="metric-value">
                      {formatCurrency(Math.abs(data.features.buckets.discretionary_spent))}
                    </p>
                  </div>
                  <div>
                    <p className="metric-label">Crescita</p>
                    <p className="metric-value">
                      {formatCurrency(Math.abs(data.features.buckets.growth_spent))}
                    </p>
                  </div>
                </div>
              </article>
              <article className="insight-block">
                <h4>Abitudini giornaliere</h4>
                <div className="insight-metric-grid">
                  <div>
                    <p className="metric-label">Giorni con spesa</p>
                    <p className="metric-value">{formatNumber(data.features.days_with_any_spend)}</p>
                  </div>
                  <div>
                    <p className="metric-label">Giorni zero-spend</p>
                    <p className="metric-value">{formatNumber(data.features.zero_spend_days)}</p>
                  </div>
                  <div>
                    <p className="metric-label">Picco giornaliero</p>
                    {data.features.max_spend_day_amount !== null ? (
                      <p className="metric-value">
                        {formatCurrency(Math.abs(data.features.max_spend_day_amount))} il{" "}
                        {data.features.max_spend_day_date ?? "-"}
                      </p>
                    ) : (
                      <p className="metric-value">—</p>
                    )}
                  </div>
                </div>
              </article>
              <article className="insight-block">
                <h4>Weekend vs giorni feriali</h4>
                <div className="insight-metric-grid">
                  <div>
                    <p className="metric-label">Weekend</p>
                    <p className="metric-value">
                      {formatCurrency(Math.abs(data.features.weekend_spent))}
                    </p>
                  </div>
                  <div>
                    <p className="metric-label">Feriali</p>
                    <p className="metric-value">
                      {formatCurrency(Math.abs(data.features.weekday_spent))}
                    </p>
                  </div>
                  <div>
                    <p className="metric-label">Differenza</p>
                    <p className="metric-value">
                      {formatSignedCurrency(
                        Math.abs(data.features.weekend_spent) -
                          Math.abs(data.features.weekday_spent)
                      )}
                    </p>
                  </div>
                </div>
              </article>
            </div>
          </section>

          <section className="insight-section">
            <header>
              <h3>Trend ultimi 3 mesi</h3>
            </header>
            {trendMonths.length ? (
              <>
                <div className="insight-trend-table-wrapper">
                  <table className="insight-trend-table">
                    <thead>
                      <tr>
                        <th>Mese</th>
                        <th>Spesa totale</th>
                        <th>Discrezionale</th>
                        <th>Crescita</th>
                      </tr>
                    </thead>
                    <tbody>
                      {trendMonths.map((item) => (
                        <tr
                          key={`${item.year}-${item.month}`}
                          className={
                            item.month === data.month && item.year === data.year ? "current" : ""
                          }
                        >
                          <td>{`${
                            MONTH_LABELS[item.month - 1] ?? item.month
                          } ${item.year}`}</td>
                          <td>{formatCurrency(Math.abs(item.features.total_expenses))}</td>
                          <td>{formatCurrency(Math.abs(item.features.buckets.discretionary_spent))}</td>
                          <td>{formatCurrency(Math.abs(item.features.buckets.growth_spent))}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {aggregates && (
                  <div className="trend-summary">
                    <div>
                      <p className="metric-label">Media 3 mesi</p>
                      <ul>
                        <li>
                          Spesa totale:{" "}
                          {formatCurrency(Math.abs(aggregates.avg_total_expenses))}
                        </li>
                        <li>
                          Essenziali:{" "}
                          {formatCurrency(Math.abs(aggregates.avg_essentials_spent))}
                        </li>
                        <li>
                          Discrezionale:{" "}
                          {formatCurrency(Math.abs(aggregates.avg_discretionary_spent))}
                        </li>
                        <li>
                          Crescita: {formatCurrency(Math.abs(aggregates.avg_growth_spent))}
                        </li>
                      </ul>
                    </div>
                    <div>
                      <p className="metric-label">Delta mese corrente vs media</p>
                      <ul>
                        <li
                          className={
                            aggregates.delta_current_vs_avg.total_expenses >= 0
                              ? "positive"
                              : "negative"
                          }
                        >
                          Spesa totale:{" "}
                          {formatSignedCurrency(aggregates.delta_current_vs_avg.total_expenses)}
                        </li>
                        <li
                          className={
                            aggregates.delta_current_vs_avg.essentials_spent >= 0
                              ? "positive"
                              : "negative"
                          }
                        >
                          Essenziali:{" "}
                          {formatSignedCurrency(aggregates.delta_current_vs_avg.essentials_spent)}
                        </li>
                        <li
                          className={
                            aggregates.delta_current_vs_avg.discretionary_spent >= 0
                              ? "positive"
                              : "negative"
                          }
                        >
                          Discrezionale:{" "}
                          {formatSignedCurrency(
                            aggregates.delta_current_vs_avg.discretionary_spent
                          )}
                        </li>
                        <li
                          className={
                            aggregates.delta_current_vs_avg.growth_spent >= 0
                              ? "positive"
                              : "negative"
                          }
                        >
                          Crescita:{" "}
                          {formatSignedCurrency(aggregates.delta_current_vs_avg.growth_spent)}
                        </li>
                      </ul>
                    </div>
                  </div>
                )}
              </>
            ) : (
              <p>Nessun dato trend da mostrare.</p>
            )}
          </section>

          <section className="insight-section">
            <header>
              <h3>Insight AI</h3>
            </header>
            <div className="insight-ai-grid">
              <article>
                <h4>Sintesi del mese</h4>
                <p>{data.insights.summary || "Nessuna sintesi disponibile."}</p>
              </article>
              <article>
                <h4>Pattern che emergono</h4>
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
              <article>
                <h4>3 micro-azioni</h4>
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
          </section>

          <section className="insight-section">
            <header>
              <h3>Regole per il prossimo mese</h3>
              <p className="insight-subtitle">
                Salva idee locali per il mese di {currentMonthLabel}. Rimangono sul tuo device.
              </p>
            </header>
            <form className="insight-rules-form">
              <label>
                Regola per ridurre un pattern
                <textarea
                  value={localRules.reducePattern}
                  onChange={handleRulesChange("reducePattern")}
                  rows={3}
                />
              </label>
              <label>
                Regola per proteggere qualcosa che funziona
                <textarea
                  value={localRules.protectPattern}
                  onChange={handleRulesChange("protectPattern")}
                  rows={3}
                />
              </label>
              <label>
                Sperimentazione (es. zero-spend days)
                <textarea
                  value={localRules.experiment}
                  onChange={handleRulesChange("experiment")}
                  rows={3}
                />
              </label>
            </form>
          </section>
        </div>
      ) : (
        !loading && <p>Seleziona un periodo e premi &quot;Carica dashboard&quot; per iniziare.</p>
      )}
    </section>
  );
};

export default InsightDashboard;
