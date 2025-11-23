import React, { useEffect, useMemo, useState } from "react";
import { fetchBehaviorInsightsExtended } from "../api";
import type { BehaviorInsightsExtended } from "../api";
import { formatCurrency, MONTH_LABELS } from "../utils/formatting";
import { derivePatternDescription, derivePatternTitle } from "../utils/insightHelpers";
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

  const netValue = data?.features.net;
  const netLabel =
    typeof netValue === "number"
      ? netValue >= 0
        ? `Saldo netto positivo (${formatCurrency(netValue)})`
        : `Saldo netto negativo (${formatCurrency(Math.abs(netValue))})`
      : "Saldo netto non disponibile";

  const summaryText =
    overview?.insight.summary_short ?? data?.insights?.summary ?? "Nessuna sintesi disponibile.";
  const patternList = overview?.insight.patterns ?? [];
  const microActions = overview?.insight.micro_actions ?? [];
  const recapBlock = overview?.recap;
  const recapCards = [
    {
      key: "recap-summary",
      title: recapBlock?.title ?? "Recap mensile",
      points: recapBlock?.summary ? [recapBlock.summary] : [],
    },
    {
      key: "recap-wins",
      title: "Cose che stanno funzionando",
      points: recapBlock?.wins ?? [],
    },
    {
      key: "recap-watchouts",
      title: "Cose da tenere d'occhio",
      points: recapBlock?.watchouts ?? [],
    },
    {
      key: "recap-focus",
      title: "Focus prossimo mese",
      points: recapBlock?.focus_next_month ?? [],
    },
  ];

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
      {overviewError && <div className="error">{overviewError}</div>}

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
                    <p className="insight-feed-title">
                      {derivePatternTitle(pattern, index)}
                    </p>
                    <p className="insight-feed-text">
                      {derivePatternDescription(pattern)}
                    </p>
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
                  <ul className="insight-suggestions">
                    {microActions.slice(0, 3).map((action, index) => (
                      <li key={`${action}-${index}`}>{action}</li>
                    ))}
                  </ul>
                </div>
              </article>
            )}
          </div>

          <div className="insight-recap-grid">
            {recapCards.map((card) => (
              <article key={card.key} className="insight-recap-card">
                <h4>{card.title}</h4>
                {card.points.length ? (
                  <ul>
                    {card.points.slice(0, 3).map((point, index) => (
                      <li key={`${card.key}-${index}`}>{point}</li>
                    ))}
                  </ul>
                ) : (
                  <p className="summary-empty">Nessun elemento.</p>
                )}
              </article>
            ))}
            {overview.recap.recap_markdown && (
              <article className="insight-recap-card insight-recap-card--markdown">
                <h4>Testo completo</h4>
                <pre>{overview.recap.recap_markdown}</pre>
              </article>
            )}
          </div>
        </>
      ) : (
        !overviewLoading && <p>Premi &quot;Genera insight&quot; per creare gli insight AI.</p>
      )}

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
    </section>

  );
};

export default InsightDashboard;
