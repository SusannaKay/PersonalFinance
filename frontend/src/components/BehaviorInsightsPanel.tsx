import React, { useMemo, useState } from "react";
import type { BehaviorInsightsResponse } from "../api";
import { fetchBehaviorInsights } from "../api";
import { formatCurrency, MONTH_LABELS } from "../utils/formatting";
import { derivePatternTitle, derivePatternDescription } from "../utils/insightHelpers";

type BehaviorInsightsPanelProps = {
  apiBaseUrl: string;
  year: number;
  month: number;
};

const BehaviorInsightsPanel: React.FC<BehaviorInsightsPanelProps> = ({
  apiBaseUrl,
  year,
  month,
}) => {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<BehaviorInsightsResponse | null>(null);
  const currentPeriodLabel = useMemo(
    () => `${MONTH_LABELS[month - 1] ?? month} ${year}`,
    [month, year]
  );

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
        <div className="behavior-controls">
          <p className="behavior-period">
            Periodo: <strong>{currentPeriodLabel}</strong>
          </p>
          <button type="button" onClick={() => void handleGenerate()} disabled={loading}>
            {loading ? "Sto generando..." : "Genera insight"}
          </button>
        </div>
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

          <div className="insight-feed">
            <article className="insight-feed-item">
              <span className="insight-icon" aria-hidden>
                📌
              </span>
              <div>
                <p className="insight-feed-title">
                  {data.features.net >= 0 ? "Saldo netto positivo" : "Saldo netto negativo"} (
                  {formatCurrency(Math.abs(data.features.net))})
                </p>
                <p className="insight-feed-text">
                  {data.insights.summary || "Nessuna sintesi disponibile."}
                </p>
              </div>
            </article>
            {data.insights.patterns.map((pattern, index) => (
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
            ))}
            {data.insights.suggestions.length > 0 && (
              <article className="insight-feed-item">
                <span className="insight-icon" aria-hidden>
                  ✅
                </span>
                <div>
                  <p className="insight-feed-title">3 cose da provare il prossimo mese</p>
                  <ul className="insight-suggestions">
                    {data.insights.suggestions.slice(0, 3).map((suggestion, index) => (
                      <li key={`${suggestion}-${index}`}>{suggestion}</li>
                    ))}
                  </ul>
                </div>
              </article>
            )}
          </div>
        </div>
      )}
    </section>
  );
};

export default BehaviorInsightsPanel;
