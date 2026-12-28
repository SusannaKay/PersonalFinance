import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { AnalysisMonthTotals } from "../../api";
import { formatCurrency, MONTH_LABELS } from "../../utils/formatting";

const INCOME_COLOR = "#2fae85";
const SPENT_COLOR = "#8b7cf0";

const monthName = (key: string) => MONTH_LABELS[Number(key.slice(5, 7)) - 1] ?? key;
const rateText = (rate: number | null) =>
  rate === null ? "–" : rate.toLocaleString("it-IT", { style: "percent", maximumFractionDigits: 0 });

type Point = AnalysisMonthTotals & { label: string };
type HistoryTooltipProps = { active?: boolean; payload?: Array<{ payload?: Point }> };

const HistoryTooltip = ({ active, payload }: HistoryTooltipProps) => {
  const point = payload?.[0]?.payload;
  if (!active || !point) return null;
  return (
    <div className="analysis-tooltip">
      <strong>{monthName(point.month)}</strong>
      <span>Entrate: {formatCurrency(point.income)}</span>
      <span>Spese: {formatCurrency(point.spent)}</span>
      <span>Rimasto: {formatCurrency(point.left)}</span>
    </div>
  );
};

export function SavingsHistoryChart({ history }: { history: AnalysisMonthTotals[] }) {
  const months = history.filter((row) => row.has_data);
  const points: Point[] = months.map((row) => ({ ...row, label: monthName(row.month).slice(0, 3) }));
  return (
    <>
      <div className="analysis-legend">
        <span><i style={{ background: INCOME_COLOR }} aria-hidden /> Entrate</span>
        <span><i style={{ background: SPENT_COLOR }} aria-hidden /> Spese</span>
      </div>
      <div className="analysis-chart" aria-hidden>
        <ResponsiveContainer width="100%" height={200}>
          <BarChart data={points} barGap={2} barCategoryGap="28%" margin={{ top: 8, right: 4, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke="#1f2a37" />
            <XAxis dataKey="label" tickLine={false} axisLine={{ stroke: "#2a3647" }} tick={{ fill: "#9aa6b2", fontSize: 12 }} />
            <YAxis
              width={52}
              tickLine={false}
              axisLine={false}
              tick={{ fill: "#9aa6b2", fontSize: 12 }}
              tickFormatter={(value: number) => value.toLocaleString("it-IT")}
            />
            <Tooltip content={<HistoryTooltip />} cursor={{ fill: "rgb(230 237 243 / 0.05)" }} />
            <Bar dataKey="income" fill={INCOME_COLOR} radius={[4, 4, 0, 0]} maxBarSize={24} isAnimationActive={false} />
            <Bar dataKey="spent" fill={SPENT_COLOR} radius={[4, 4, 0, 0]} maxBarSize={24} isAnimationActive={false} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <details className="analysis-how">
        <summary>Vedi i numeri</summary>
        <div className="analysis-scroll">
          <table className="analysis-table">
            <thead>
              <tr>
                <th>Mese</th>
                <th className="num">Entrate</th>
                <th className="num">Spese</th>
                <th className="num">Rimasto</th>
                <th className="num">Risparmio</th>
              </tr>
            </thead>
            <tbody>
              {months.map((row) => (
                <tr key={row.month}>
                  <td>{monthName(row.month)}</td>
                  <td className="num">{formatCurrency(row.income)}</td>
                  <td className="num">{formatCurrency(row.spent)}</td>
                  <td className="num">{formatCurrency(row.left)}</td>
                  <td className="num">{rateText(row.rate)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </>
  );
}
