import React, { useEffect, useMemo, useState } from "react";
import { fetchBehaviorInsightsExtended } from "../api";
import type { BehaviorInsightsExtended } from "../api";
import { formatCurrency, MONTH_LABELS } from "../utils/formatting";
import { useMonthlyAIOverview } from "../hooks/useMonthlyAIOverview";

type InsightDashboardProps = {
  apiBaseUrl: string;
  year: number;
  month: number;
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

const InsightDashboard: React.FC<InsightDashboardProps> = ({ apiBaseUrl, year, month }) => {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<BehaviorInsightsExtended | null>(null);
  const [localRules, setLocalRules] = useState<LocalRules>(() => readStoredRules(year, month));
  const {
    overview,
    loading: overviewLoading,
    error: overviewError,
    loadOverview,
  } = useMonthlyAIOverview(apiBaseUrl, year, month);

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

  useEffect(() => {
    if (!overview) {
      return;
    }
    setLocalRules((prev) => {
      if (prev.reducePattern || prev.protectPattern || prev.experiment) {
        return prev;
      }
      const focus = overview.recap.focus_next_month || [];
      if (!focus.length) {
        return prev;
      }
      return {
        reducePattern: focus[0] ?? "",
        protectPattern: focus[1] ?? "",
        experiment: focus[2] ?? "",
      };
    });
  }, [overview]);

  const currentMonthLabel = useMemo(
    () => `${MONTH_LABELS[month - 1] ?? month} ${year}`,
    [month, year]
  );

  const handleLoadDashboard = async () => {
    void loadOverview();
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
          <p className="behavior-period">
            Periodo: <strong>{currentMonthLabel}</strong>
          </p>
          <button
            type="button"
            onClick={() => void handleLoadDashboard()}
            disabled={loading || overviewLoading}
          >
            {loading ? "Sto caricando la dashboard..." : "Genera insight"}
          </button>
        </div>
      </header>
      {overviewLoading && (
        <p className="insight-loading-hint">Sto generando insight e recap...</p>
      )}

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
            {overviewError && <div className="error">{overviewError}</div>}
            {overview ? (
              <div className="insight-ai-grid">
                <article>
                  <h4>Sintesi del mese</h4>
                  <p>{overview.insight.summary_short || "Nessuna sintesi disponibile."}</p>
                </article>
                <article>
                  <h4>Pattern che emergono</h4>
                  {overview.insight.patterns.length ? (
                    <ul>
                      {overview.insight.patterns.map((pattern, index) => (
                        <li key={`${pattern}-${index}`}>{pattern}</li>
                      ))}
                    </ul>
                  ) : (
                    <p>Nessun pattern rilevato.</p>
                  )}
                </article>
                <article>
                  <h4>3 micro-azioni</h4>
                  {overview.insight.micro_actions.length ? (
                    <ol>
                      {overview.insight.micro_actions.map((suggestion, index) => (
                        <li key={`${suggestion}-${index}`}>{suggestion}</li>
                      ))}
                    </ol>
                  ) : (
                    <p>Nessuna azione suggerita.</p>
                  )}
                </article>
              </div>
            ) : (
              !overviewLoading && <p>Premi &quot;Genera insight&quot; per creare gli insight AI.</p>
            )}
          </section>

          <section className="insight-section insight-recap">
            <header className="insight-recap-header">
              <div>
                <h3>Recap AI del mese</h3>
                <p className="insight-subtitle">
                  Genera una sintesi narrativa per {currentMonthLabel}.
                </p>
              </div>
            </header>
            {overview && (
              <p className="insight-subtitle">
                Recap generato da un unico prompt con focus comportamentale.
              </p>
            )}
            {overviewLoading && <p>Sto generando il recap...</p>}
            {overviewError && <div className="error">{overviewError}</div>}
            {overview ? (
              <div className="insight-ai-grid insight-recap-grid">
                <article>
                  <h4>{overview.recap.title || "Titolo del recap"}</h4>
                  <p>{overview.recap.summary || "La sintesi verrà mostrata qui."}</p>
                </article>
                <article>
                  <h4>Cose che stanno funzionando</h4>
                  {overview.recap.wins.length ? (
                    <ul>
                      {overview.recap.wins.map((item, index) => (
                        <li key={`${item}-${index}`}>{item}</li>
                      ))}
                    </ul>
                  ) : (
                    <p>Nessun elemento.</p>
                  )}
                </article>
                <article>
                  <h4>Cose da tenere d&apos;occhio</h4>
                  {overview.recap.watchouts.length ? (
                    <ul>
                      {overview.recap.watchouts.map((item, index) => (
                        <li key={`${item}-${index}`}>{item}</li>
                      ))}
                    </ul>
                  ) : (
                    <p>Nessun elemento.</p>
                  )}
                </article>
                <article>
                  <h4>3 focus per il prossimo mese</h4>
                  {overview.recap.focus_next_month.length ? (
                    <ol>
                      {overview.recap.focus_next_month.map((item, index) => (
                        <li key={`${item}-${index}`}>{item}</li>
                      ))}
                    </ol>
                  ) : (
                    <p>Nessun elemento.</p>
                  )}
                </article>
                {overview.recap.recap_markdown && (
                  <article className="recap-markdown-card">
                    <h4>Testo completo</h4>
                    <pre>{overview.recap.recap_markdown}</pre>
                  </article>
                )}
              </div>
            ) : (
              !overviewLoading && <p>Premi &quot;Genera insight&quot; per creare il riepilogo.</p>
            )}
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
