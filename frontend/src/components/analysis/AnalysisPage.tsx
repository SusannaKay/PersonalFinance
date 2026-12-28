import "./analysis.css";
import type { AnalysisCategory, AnalysisRecurring, MonthlyAnalysis, SavingsObjective } from "../../api";
import { useMonthlyAnalysis } from "../../hooks/useMonthlyAnalysis";
import { formatCurrency, MONTH_LABELS } from "../../utils/formatting";
import { SkeletonBlock } from "../common/Skeleton";
import { SavingsHistoryChart } from "./SavingsHistoryChart";
import { SavingsSimulator } from "./SavingsSimulator";

type AnalysisPageProps = {
  apiBaseUrl: string;
  year: number;
  month: number;
  savingsObjectives: SavingsObjective[];
  onOpenUploadDialog: () => void;
  onOpenCategory: (categoryId: string) => void;
};

const POINT_ANCHORS = {
  category: "analysis-categories",
  recurring: "analysis-recurring",
  small: "analysis-small",
} as const;

const FREQUENCY: Record<number, string> = {
  1: "ogni mese",
  2: "ogni 2 mesi",
  3: "ogni 3 mesi",
  4: "ogni 4 mesi",
  6: "ogni 6 mesi",
  12: "ogni anno",
};

const percent = (value: number) =>
  value.toLocaleString("it-IT", { style: "percent", maximumFractionDigits: 0 });
const inMonth = (month: number) => {
  const name = (MONTH_LABELS[month - 1] ?? "").toLowerCase();
  return `${name.startsWith("a") ? "ad" : "a"} ${name}`;
};
const signed = (value: number) => `${value > 0 ? "+" : value < 0 ? "−" : ""}${formatCurrency(Math.abs(value))}`;
const shortDate = (iso: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString("it-IT", { day: "numeric", month: "long" });
const listOf = (items: string[]) =>
  items.length < 2 ? (items[0] ?? "") : `${items.slice(0, -1).join(", ")} e ${items[items.length - 1]}`;
const monthNames = (keys: string[]) =>
  listOf(keys.map((key) => (MONTH_LABELS[Number(key.slice(5, 7)) - 1] ?? key).toLowerCase()));

function CategoryRow({ row, max, onOpen }: { row: AnalysisCategory; max: number; onOpen: () => void }) {
  const width = (value: number) => `${max > 0 ? Math.min(value / max, 1) * 100 : 0}%`;
  const driver = row.delta !== null && row.delta >= 5 ? row.drivers[0] : undefined;
  return (
    <li className="analysis-category">
      <div className="analysis-category__name">
        <button type="button" className="analysis-link" onClick={onOpen} title="Vedi i movimenti">
          {row.label}
        </button>
        {driver && <small>Soprattutto {driver.merchant}: {signed(driver.delta)}</small>}
      </div>
      <div className="analysis-category__bar" aria-hidden>
        <span style={{ width: width(row.spent) }} />
        {row.average !== null && <i style={{ left: width(row.average) }} />}
      </div>
      <strong className="num">{formatCurrency(row.spent)}</strong>
      <span className="num analysis-delta">
        {row.delta === null ? "" : Math.abs(row.delta) < 1 ? "come al solito" : signed(row.delta)}
      </span>
    </li>
  );
}

function recurringNote(item: AnalysisRecurring) {
  if (!item.active) return item.last_date ? `Ultimo addebito ${shortDate(item.last_date)}: forse è finito` : "";
  if (item.price_change) {
    return `Aumentato da ${formatCurrency(item.price_change.from)} a ${formatCurrency(item.price_change.to)}`;
  }
  if (item.due_this_month) return "Non ancora addebitato questo mese";
  return "";
}

function AnalysisContent({ analysis, savingsObjectives, onOpenCategory }: {
  analysis: MonthlyAnalysis;
  savingsObjectives: SavingsObjective[];
  onOpenCategory: (categoryId: string) => void;
}) {
  const { summary, coverage, forecast, small_purchases: small, cleanup } = analysis;
  const baselineText = monthNames(analysis.baseline_months);
  const difference = summary.average_spent === null ? null : summary.spent - summary.average_spent;
  const maxCategory = Math.max(0, ...analysis.categories.map((row) => Math.max(row.spent, row.average ?? 0)));
  const active = analysis.recurring.filter((item) => item.active);
  const annualRecurring = active.reduce((sum, item) => sum + item.annual_cost, 0);
  const objective = savingsObjectives.find((item) => item.remaining_amount > 0) ?? null;

  const tiles = [
    {
      label: "Speso",
      value: formatCurrency(summary.spent),
      helper:
        difference === null
          ? "Nessun mese precedente per il confronto"
          : `${signed(difference)} rispetto alla tua media`,
    },
    { label: "Entrate", value: formatCurrency(summary.income), helper: "Senza rimborsi e giroconti" },
    {
      label: "Rimasto",
      value: formatCurrency(summary.left),
      helper: summary.rate === null ? "Nessuna entrata registrata" : `${percent(summary.rate)} delle entrate`,
    },
    {
      label: "Fisse e variabili",
      value: formatCurrency(summary.recurring_spent),
      helper: `ricorrenti, più ${formatCurrency(summary.variable_spent)} variabili`,
    },
  ];

  return (
    <div className="analysis-page">
      <section className="card analysis-card">
        <h2>Dove sono andati i soldi {inMonth(analysis.month)} {analysis.year}</h2>
        <p className="analysis-lead">
          {coverage.complete
            ? "Il mese è completo."
            : `I dati arrivano al ${coverage.covered_day} ${MONTH_LABELS[analysis.month - 1]?.toLowerCase()}.`}{" "}
          {baselineText &&
            (coverage.complete
              ? `La media è quella di ${baselineText}.`
              : `La media considera gli stessi giorni di ${baselineText}.`)}
        </p>
        <dl className="analysis-tiles">
          {tiles.map((tile) => (
            <div key={tile.label}>
              <dt>{tile.label}</dt>
              <dd>{tile.value}</dd>
              <dd className="analysis-helper">{tile.helper}</dd>
            </div>
          ))}
        </dl>
      </section>

      {analysis.starting_points.length > 0 && (
        <section className="card analysis-card">
          <h3>Da dove partire</h3>
          <p className="analysis-lead">Le voci che pesano di più tra quelle su cui puoi incidere.</p>
          <ol className="analysis-points">
            {analysis.starting_points.map((point) => (
              <li key={`${point.kind}-${point.title}`}>
                <a href={`#${POINT_ANCHORS[point.kind]}`}>{point.title}</a>
                <strong className="num">
                  {point.kind === "category" ? signed(point.monthly) : formatCurrency(point.monthly)}
                </strong>
                <small>
                  {point.kind === "category"
                    ? `questo mese${point.driver ? `, soprattutto ${point.driver}` : ""}`
                    : `al mese${point.annual ? `, ${formatCurrency(point.annual)} all'anno` : ""}`}
                </small>
              </li>
            ))}
          </ol>
        </section>
      )}

      <div className="analysis-columns">
        {forecast && (
          <section className="card analysis-card">
            <h3>Come può finire il mese</h3>
            <p className="analysis-figure">{formatCurrency(forecast.expected)}</p>
            <p className="analysis-lead">
              di spese previste
              {forecast.high - forecast.low >= 1 &&
                `, fra ${formatCurrency(forecast.low)} e ${formatCurrency(forecast.high)}`}
              . Con le entrate registrate finora ti resterebbero {formatCurrency(forecast.left_if_income_stops)}.
            </p>
            <ul className="analysis-sum">
              <li><span>Già speso</span><b className="num">{formatCurrency(forecast.spent_so_far)}</b></li>
              <li>
                <span>
                  Ricorrenti in arrivo
                  {forecast.recurring_due.length > 0 && (
                    <small>{listOf(forecast.recurring_due.map((item) => item.merchant))}</small>
                  )}
                </span>
                <b className="num">{formatCurrency(forecast.recurring_due_total)}</b>
              </li>
              <li>
                <span>Quello che spendi di solito dopo il giorno {forecast.covered_day}</span>
                <b className="num">{formatCurrency(forecast.variable_after_average)}</b>
              </li>
            </ul>
            <details className="analysis-how">
              <summary>Da dove vengono i numeri</summary>
              <p>
                L'ultima riga è la media delle spese non ricorrenti fatte dopo il giorno {forecast.covered_day} a{" "}
                {baselineText}. L'intervallo usa il mese più leggero e quello più pesante. Le spese eccezionali non
                si possono prevedere.
              </p>
            </details>
          </section>
        )}

        <section className="card analysis-card">
          <h3>Entrate e spese, ultimi mesi</h3>
          <SavingsHistoryChart history={analysis.history} />
        </section>
      </div>

      <section className="card analysis-card" id="analysis-categories">
        <h3>Categorie rispetto al solito</h3>
        <p className="analysis-lead">
          {baselineText
            ? "La barra è quanto hai speso, la tacca è la tua media. In alto le categorie salite di più."
            : "Serve almeno un mese precedente per calcolare la media."}
        </p>
        <ul className="analysis-categories">
          {analysis.categories.map((row) => (
            <CategoryRow
              key={row.category_id}
              row={row}
              max={maxCategory}
              onOpen={() => onOpenCategory(row.category_id)}
            />
          ))}
        </ul>
      </section>

      <div className="analysis-columns">
        <section className="card analysis-card" id="analysis-recurring">
          <h3>Spese ricorrenti</h3>
          {analysis.recurring.length ? (
            <>
              <p className="analysis-figure">{formatCurrency(annualRecurring)}</p>
              <p className="analysis-lead">all'anno, {formatCurrency(annualRecurring / 12)} al mese</p>
              <ul className="analysis-recurring">
                {analysis.recurring.map((item) => (
                  <li key={item.merchant} className={item.active ? undefined : "is-ended"}>
                    <span>
                      {item.merchant}
                      <small>
                        {formatCurrency(item.amount)} {FREQUENCY[item.interval_months] ?? `ogni ${item.interval_months} mesi`}
                      </small>
                      {recurringNote(item) && <small className={item.price_change ? "analysis-note" : undefined}>{recurringNote(item)}</small>}
                    </span>
                    <b className="num">{formatCurrency(item.annual_cost)}<small>all'anno</small></b>
                  </li>
                ))}
              </ul>
            </>
          ) : (
            <p className="summary-empty">Nessuna spesa regolare trovata finora.</p>
          )}
          <details className="analysis-how">
            <summary>Come vengono riconosciute</summary>
            <p>
              Sono gli addebiti dello stesso esercente a distanza regolare e con importo simile, più quelli che hai
              confermato in Pianificazione. Lì puoi anche ignorare una voce riconosciuta per sbaglio. Quelle
              forse finite non entrano nel totale.
            </p>
          </details>
        </section>

        <section className="card analysis-card" id="analysis-small">
          <h3>Piccole spese fino a {small.limit.toLocaleString("it-IT")} €</h3>
          <p className="analysis-figure">{formatCurrency(small.total)}</p>
          <p className="analysis-lead">
            in {small.count} {small.count === 1 ? "acquisto" : "acquisti"} questo mese
            {small.average_same_days !== null &&
              `, di solito ${formatCurrency(small.average_same_days)}${coverage.complete ? "" : " negli stessi giorni"}`}
            .
          </p>
          {small.merchants.length > 0 && (
            <ul className="analysis-sum">
              {small.merchants.map((item) => (
                <li key={item.merchant}>
                  <span>{item.merchant}<small>{item.count} volte</small></span>
                  <b className="num">{formatCurrency(item.total)}</b>
                </li>
              ))}
            </ul>
          )}
          {small.annual_estimate !== null && (
            <p>
              Con il ritmo di {baselineText} fanno circa <b>{formatCurrency(small.annual_estimate)}</b> all'anno.
            </p>
          )}
          <details className="analysis-how">
            <summary>Da dove vengono i numeri</summary>
            <p>
              Ogni spesa non ricorrente fino a {small.limit.toLocaleString("it-IT")} €. L'elenco mostra dove hai
              comprato almeno 3 volte. La stima annua è la media mensile moltiplicata per 12.
            </p>
          </details>
        </section>
      </div>

      <section className="card analysis-card">
        <h3>Prova a cambiare qualcosa</h3>
        <SavingsSimulator
          key={`${analysis.year}-${analysis.month}`}
          analysis={analysis}
          monthsText={monthNames(analysis.simulator.months)}
          objective={objective}
        />
      </section>

      <section className="card analysis-card">
        <h3>Cosa controllare nei dati</h3>
        <ul className="analysis-checks">
          <li>
            {cleanup.unknown_count > 0 ? (
              <>
                {cleanup.unknown_count} {cleanup.unknown_count === 1 ? "spesa" : "spese"} senza categoria, per{" "}
                {formatCurrency(cleanup.unknown_total)}.{" "}
                <button type="button" className="analysis-link" onClick={() => onOpenCategory("unknown")}>
                  {cleanup.unknown_count === 1 ? "Sistemala" : "Sistemale"}
                </button>
              </>
            ) : (
              "Tutte le spese hanno una categoria."
            )}
          </li>
          {cleanup.transfers_count > 0 && (
            <li>
              Non contati come spese perché sembrano giroconti: {formatCurrency(cleanup.transfers_total)} (
              {listOf(cleanup.transfers.map((item) => `${item.merchant}, ${shortDate(item.date)}`))}).
            </li>
          )}
          {summary.set_aside > 0 && (
            <li>Messi in Investimenti & Risparmio, quindi non contati come spese: {formatCurrency(summary.set_aside)}.</li>
          )}
          {cleanup.refunds_count > 0 && (
            <li>
              Rimborsi per {formatCurrency(cleanup.refunds_total)}: non sono contati fra le entrate e non abbassano
              la spesa della categoria.
            </li>
          )}
        </ul>
        <p className="analysis-helper">
          Per questo il totale può essere diverso da quello della Dashboard, che conta ogni uscita. Le analisi
          sono calcolate sul tuo Mac e servono a leggere i dati: non sono consigli finanziari.
        </p>
      </section>
    </div>
  );
}

export default function AnalysisPage({
  apiBaseUrl,
  year,
  month,
  savingsObjectives,
  onOpenUploadDialog,
  onOpenCategory,
}: AnalysisPageProps) {
  const { data, error, loading } = useMonthlyAnalysis(apiBaseUrl, year, month);

  if (loading) return <SkeletonBlock height={320} label="Calcolo l'analisi…" />;
  if (error || !data) {
    return <div className="card analysis-card"><p className="form-error">{error ?? "Analisi non disponibile."}</p></div>;
  }
  if (!data.has_data) {
    return (
      <div className="card analysis-card">
        <h2>Nessun movimento {inMonth(month)} {year}</h2>
        <p className="analysis-lead">Scegli un altro mese in alto, oppure importa l'estratto conto.</p>
        <button type="button" className="primary-button" onClick={onOpenUploadDialog}>Importa estratto</button>
      </div>
    );
  }
  return (
    <AnalysisContent analysis={data} savingsObjectives={savingsObjectives} onOpenCategory={onOpenCategory} />
  );
}
