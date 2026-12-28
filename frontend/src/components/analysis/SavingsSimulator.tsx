import { useState } from "react";
import type { MonthlyAnalysis, SavingsObjective } from "../../api";
import { formatCurrency } from "../../utils/formatting";

type SavingsSimulatorProps = {
  analysis: MonthlyAnalysis;
  monthsText: string;
  objective: SavingsObjective | null;
};

const monthsToGoal = (remaining: number, perMonth: number) =>
  perMonth > 0 ? Math.ceil(remaining / perMonth) : null;

const goalText = (months: number | null) =>
  months === null ? "non ci arrivi" : months === 1 ? "1 mese" : `${months} mesi`;

export function SavingsSimulator({ analysis, monthsText, objective }: SavingsSimulatorProps) {
  const [cuts, setCuts] = useState<Record<string, number>>({});
  const [dropped, setDropped] = useState<Record<string, boolean>>({});

  const { categories, average_left: averageLeft, average_income: averageIncome } = analysis.simulator;
  const optional = analysis.recurring.filter((item) => item.active && item.category_id !== "housing");

  const fromCategories = categories.reduce(
    (sum, row) => sum + (row.monthly * (cuts[row.category_id] ?? 0)) / 100,
    0
  );
  const fromRecurring = optional.reduce(
    (sum, item) => sum + (dropped[item.merchant] ? item.monthly_cost : 0),
    0
  );
  const saved = fromCategories + fromRecurring;
  const touched = saved > 0;
  const remaining = objective?.remaining_amount ?? 0;

  if (!categories.length && !optional.length) {
    return <p className="summary-empty">Serve almeno un mese intero di dati per fare una simulazione.</p>;
  }

  return (
    <div className="analysis-simulator">
      <div className="analysis-simulator__inputs">
        {categories.length > 0 && <h4>Se spendo meno in…</h4>}
        {categories.map((row) => {
          const cut = cuts[row.category_id] ?? 0;
          return (
            <label key={row.category_id} className="analysis-slider">
              <span>
                {row.label}
                <small>{formatCurrency(row.monthly)} al mese</small>
              </span>
              <input
                type="range"
                min={0}
                max={100}
                step={5}
                value={cut}
                aria-valuetext={`${cut}% in meno`}
                onChange={(event) =>
                  setCuts((prev) => ({ ...prev, [row.category_id]: Number(event.target.value) }))
                }
              />
              <output>{cut ? `−${cut}%` : "0%"}</output>
            </label>
          );
        })}
        {optional.length > 0 && <h4>Se tolgo…</h4>}
        {optional.map((item) => (
          <label key={item.merchant} className="analysis-check">
            <input
              type="checkbox"
              checked={dropped[item.merchant] ?? false}
              onChange={(event) =>
                setDropped((prev) => ({ ...prev, [item.merchant]: event.target.checked }))
              }
            />
            <span>{item.merchant}</span>
            <small>{formatCurrency(item.monthly_cost)} al mese</small>
          </label>
        ))}
      </div>
      <aside className="analysis-simulator__result" aria-live="polite">
        <p className="section-label">Ti resterebbero in più</p>
        <strong>{formatCurrency(saved)}</strong>
        <span>al mese, {formatCurrency(saved * 12)} in un anno</span>
        {averageLeft !== null && averageIncome !== null && averageIncome > 0 && (
          <p>
            A fine mese ti rimangono in media {formatCurrency(averageLeft)}
            {touched && <>, diventerebbero <b>{formatCurrency(averageLeft + saved)}</b></>}.
          </p>
        )}
        {objective && remaining > 0 && averageLeft !== null && (
          <p>
            Per «{objective.name}» mancano {formatCurrency(remaining)}. Mettendo da parte tutto quello che
            rimane: {goalText(monthsToGoal(remaining, averageLeft))}
            {touched && <>, con la simulazione <b>{goalText(monthsToGoal(remaining, averageLeft + saved))}</b></>}.
          </p>
        )}
        {touched && (
          <button
            type="button"
            className="ghost-button"
            onClick={() => {
              setCuts({});
              setDropped({});
            }}
          >
            Azzera
          </button>
        )}
        <details className="analysis-how">
          <summary>Da dove vengono i numeri</summary>
          <p>
            La base è la spesa media di {monthsText}. Le categorie non comprendono le spese ricorrenti, che
            trovi nell'elenco sotto: così niente viene contato due volte. È solo un conto, non cambia budget o movimenti.
          </p>
        </details>
      </aside>
    </div>
  );
}
