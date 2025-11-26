import React, { useCallback, useEffect, useMemo, useState } from "react";
import { fetchBehaviorInsightsExtended } from "../api";
import type { BehaviorInsightsExtended, MonthlyChecklistBlock } from "../api";
import { formatCurrency, MONTH_LABELS } from "../utils/formatting";
import { derivePatternDescription, derivePatternTitle } from "../utils/insightHelpers";
import { useMonthlyAIOverview } from "../hooks/useMonthlyAIOverview";

type InsightDashboardProps = {
  apiBaseUrl: string;
  year: number;
  month: number;
  onOpenUploadDialog?: () => void;
};

const InsightDashboard: React.FC<InsightDashboardProps> = ({
  apiBaseUrl,
  year,
  month,
  onOpenUploadDialog,
}) => {
  const [behaviorLoading, setBehaviorLoading] = useState(false);
  const [behaviorError, setBehaviorError] = useState<string | null>(null);
  const [behaviorData, setBehaviorData] = useState<BehaviorInsightsExtended | null>(null);
  const {
    data: overview,
    loading: overviewLoading,
    error: overviewError,
    loadFromServer,
    updateChecklist,
  } = useMonthlyAIOverview(apiBaseUrl, year, month);

  const currentMonthLabel = useMemo(
    () => `${MONTH_LABELS[month - 1] ?? month} ${year}`,
    [month, year]
  );

  const loadBehavior = useCallback(async () => {
    setBehaviorLoading(true);
    setBehaviorError(null);
    try {
      const payload = await fetchBehaviorInsightsExtended(apiBaseUrl, year, month);
      setBehaviorData(payload);
    } catch (err) {
      setBehaviorData(null);
      setBehaviorError(
        (err as Error).message || "Errore durante il caricamento della dashboard."
      );
    } finally {
      setBehaviorLoading(false);
    }
  }, [apiBaseUrl, year, month]);

  useEffect(() => {
    void loadBehavior();
    void loadFromServer(false);
  }, [loadBehavior, loadFromServer]);

  const handleLoadDashboard = useCallback(() => {
    void loadBehavior();
    void loadFromServer(true);
  }, [loadBehavior, loadFromServer]);

  const featureMetrics = useMemo(() => {
    if (!behaviorData) return [];
    const { features } = behaviorData;
    return [
      { label: "Spesa totale", value: formatCurrency(Math.abs(features.total_expenses)) },
      { label: "Entrate totali", value: formatCurrency(features.total_income) },
      { label: "Netto", value: formatCurrency(features.net) },
      { label: "Essenziali", value: formatCurrency(Math.abs(features.buckets.essentials_spent)) },
      {
        label: "Discrezionale",
        value: formatCurrency(Math.abs(features.buckets.discretionary_spent)),
      },
      { label: "Crescita", value: formatCurrency(Math.abs(features.buckets.growth_spent)) },
    ];
  }, [behaviorData]);

  const trendDeltas = behaviorData?.trend?.aggregates?.delta_current_vs_avg;
  const trendCards = useMemo(() => {
    if (!trendDeltas) return [] as { label: string; value: string }[];
    return [
      { label: "Totale vs media 3m", value: formatCurrency(trendDeltas.total_expenses) },
      {
        label: "Discrezionale vs media 3m",
        value: formatCurrency(trendDeltas.discretionary_spent),
      },
      {
        label: "Essenziali vs media 3m",
        value: formatCurrency(trendDeltas.essentials_spent),
      },
      { label: "Crescita vs media 3m", value: formatCurrency(trendDeltas.growth_spent) },
    ];
  }, [trendDeltas]);

  const netValue = behaviorData?.features.net;
  const netLabel =
    typeof netValue === "number"
      ? netValue >= 0
        ? `Saldo netto positivo (${formatCurrency(netValue)})`
        : `Saldo netto negativo (${formatCurrency(Math.abs(netValue))})`
      : "Saldo netto non disponibile";

  const summaryText =
    overview?.insight.summary_short ??
    behaviorData?.insights?.summary ??
    "Nessuna sintesi disponibile.";
  const patternList = overview?.insight.patterns ?? [];
  const microActions = overview?.insight.micro_actions ?? [];
  const recapBlock = overview?.recap;
  const checklist: MonthlyChecklistBlock =
    overview?.checklist ?? { micro_actions_done: [], focus_done: [] };

  return (
    <section className="card insight-dashboard">
      <header className="insight-dashboard-header">
        <div>
          <p className="section-label">Insight Dashboard</p>
          <h2>Dati comportamentali con contesto</h2>
          <p className="insight-panel-title">AI Insights – {currentMonthLabel}</p>
          <p className="insight-subtitle">
            Seleziona un periodo per esplorare KPI, trend ed insight suggeriti dall'AI.
          </p>
        </div>
        <div className="insight-controls">
          <p className="behavior-period">
            Periodo: <strong>{currentMonthLabel}</strong>
          </p>
          <div className="insight-actions" style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
            {onOpenUploadDialog && (
              <button type="button" className="ghost-button" onClick={onOpenUploadDialog}>
                Carica file
              </button>
            )}
            <button
              type="button"
              onClick={handleLoadDashboard}
              disabled={behaviorLoading || overviewLoading}
            >
              {overviewLoading ? "Sto generando insight..." : "Genera insight"}
            </button>
          </div>
        </div>
      </header>

      {(behaviorLoading || overviewLoading) && (
        <p className="insight-loading-hint">Sto generando insight e recap...</p>
      )}

      {behaviorError && <div className="error">{behaviorError}</div>}
      {overviewError && <div className="error">{overviewError}</div>}

      {behaviorData && (
        <div className="behavior-content">
          <div className="behavior-metrics">
            {featureMetrics.map((item) => (
              <div key={item.label} className="behavior-metric">
                <p className="metric-label">{item.label}</p>
                <p className="metric-value">{item.value}</p>
              </div>
            ))}
          </div>
          {trendCards.length > 0 && (
            <div className="insight-recap-grid" style={{ marginTop: "12px" }}>
              {trendCards.map((card) => (
                <article key={card.label} className="insight-recap-card">
                  <h4>{card.label}</h4>
                  <p>{card.value}</p>
                </article>
              ))}
            </div>
          )}
        </div>
      )}

      {overview ? (
        <>
          <div className="insight-feed">
            <article className="insight-feed-item">
              <span className="insight-icon" aria-hidden>
                📌
              </span>
              <div>
                <p className="insight-feed-title">{netLabel}</p>
                <p className="insight-feed-text">{summaryText}</p>
              </div>
            </article>

            {patternList.length ? (
              patternList.map((pattern, index) => (
                <article key={`${pattern}-${index}`} className="insight-feed-item">
                  <span className="insight-icon" aria-hidden>
                    ⚠️
                  </span>
                  <div>
                    <p className="insight-feed-title">{derivePatternTitle(pattern, index)}</p>
                    <p className="insight-feed-text">{derivePatternDescription(pattern)}</p>
                  </div>
                </article>
              ))
            ) : (
              <article className="insight-feed-item">
                <span className="insight-icon" aria-hidden>
                  ⚠️
                </span>
                <div>
                  <p className="insight-feed-title">Pattern in evidenza</p>
                  <p className="insight-feed-text">Nessun pattern rilevato.</p>
                </div>
              </article>
            )}

            {microActions.length > 0 && (
              <article className="insight-feed-item">
                <span className="insight-icon" aria-hidden>
                  ✅
                </span>
                <div>
                  <p className="insight-feed-title">3 micro-azioni suggerite</p>
                  <div className="insight-suggestions" style={{ display: "grid", gap: "8px" }}>
                    {microActions.map((action, index) => (
                      <label key={`${action}-${index}`} style={{ display: "flex", gap: "8px", alignItems: "center" }}>
                        <input
                          type="checkbox"
                          checked={checklist.micro_actions_done[index] ?? false}
                          onChange={(e) => {
                            if (!overview) return;
                            const updated: MonthlyChecklistBlock = {
                              micro_actions_done: [...checklist.micro_actions_done],
                              focus_done: [...checklist.focus_done],
                            };
                            updated.micro_actions_done[index] = e.target.checked;
                            updateChecklist(updated);
                          }}
                        />
                        {action}
                      </label>
                    ))}
                  </div>
                </div>
              </article>
            )}
          </div>

          <div className="insight-recap-grid">
            <article className="insight-recap-card">
              <h4>{recapBlock?.title || "Recap sintetico"}</h4>
              <p>{recapBlock?.summary || "Nessun recap disponibile."}</p>
            </article>
            <article className="insight-recap-card">
              <h4>Cose che stanno funzionando</h4>
              {recapBlock?.wins?.length ? (
                <ul>
                  {recapBlock.wins.map((point, index) => (
                    <li key={`win-${index}`}>{point}</li>
                  ))}
                </ul>
              ) : (
                <p className="summary-empty">Nessun elemento.</p>
              )}
            </article>
            <article className="insight-recap-card">
              <h4>Cose da tenere d'occhio</h4>
              {recapBlock?.watchouts?.length ? (
                <ul>
                  {recapBlock.watchouts.map((point, index) => (
                    <li key={`watch-${index}`}>{point}</li>
                  ))}
                </ul>
              ) : (
                <p className="summary-empty">Nessun elemento.</p>
              )}
            </article>
            <article className="insight-recap-card">
              <h4>3 focus per il prossimo mese</h4>
              {recapBlock?.focus_next_month?.length ? (
                <div className="insight-suggestions" style={{ display: "grid", gap: "8px" }}>
                  {recapBlock.focus_next_month.map((text, index) => (
                    <label key={`focus-${index}`} style={{ display: "flex", gap: "8px", alignItems: "center" }}>
                      <input
                        type="checkbox"
                        checked={checklist.focus_done[index] ?? false}
                        onChange={(e) => {
                          if (!overview) return;
                          const updated: MonthlyChecklistBlock = {
                            micro_actions_done: [...checklist.micro_actions_done],
                            focus_done: [...checklist.focus_done],
                          };
                          updated.focus_done[index] = e.target.checked;
                          updateChecklist(updated);
                        }}
                      />
                      {text}
                    </label>
                  ))}
                </div>
              ) : (
                <p className="summary-empty">Nessun elemento.</p>
              )}
            </article>
            {recapBlock?.recap_markdown && (
              <article className="insight-recap-card insight-recap-card--markdown">
                <h4>Testo completo</h4>
                <pre>{recapBlock.recap_markdown}</pre>
              </article>
            )}
          </div>
        </>
      ) : (
        !overviewLoading && <p>Premi "Genera insight" per creare gli insight AI.</p>
      )}
    </section>
  );
};

export default InsightDashboard;
