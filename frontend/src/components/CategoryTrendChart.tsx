import { useCallback, useMemo, useState } from "react";
import type { ChangeEvent } from "react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
} from "recharts";
import { fetchCategoryMonthlyTrend } from "../api";
import type { CategoryMonthlyTrend } from "../api";

type CategoryTrendChartProps = {
  apiBaseUrl: string;
  categoryId: string;
};

const MONTH_LABELS: Record<number, string> = {
  1: "Gen",
  2: "Feb",
  3: "Mar",
  4: "Apr",
  5: "Mag",
  6: "Giu",
  7: "Lug",
  8: "Ago",
  9: "Set",
  10: "Ott",
  11: "Nov",
  12: "Dic",
};

const CategoryTrendChart = ({ apiBaseUrl, categoryId }: CategoryTrendChartProps) => {
  const currentYear = new Date().getFullYear();
  const [year, setYear] = useState(currentYear);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<CategoryMonthlyTrend | null>(null);

  const handleLoadTrend = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const nextData = await fetchCategoryMonthlyTrend(apiBaseUrl, categoryId, year);
      setData(nextData);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Impossibile caricare il trend");
    } finally {
      setLoading(false);
    }
  }, [apiBaseUrl, categoryId, year]);

  const chartData = useMemo(() => {
    if (!data) return [];
    return data.points.map((point) => ({
      monthLabel: MONTH_LABELS[point.month] ?? String(point.month),
      value: Math.abs(point.amount),
    }));
  }, [data]);

  const allZero =
    data && data.points.length ? data.points.every((point) => point.amount === 0) : false;

  const handleYearChange = (event: ChangeEvent<HTMLInputElement>) => {
    const nextYear = Number(event.target.value);
    setYear(Number.isNaN(nextYear) || nextYear <= 0 ? currentYear : nextYear);
  };

  return (
    <div className="category-trend-chart">
      <div className="category-trend-header">
        <div>
          <p className="section-label">Andamento mensile</p>
          <h4>{data ? data.year : year}</h4>
        </div>
        <div
          className="category-trend-controls merchant-actions"
          style={{ display: "flex", alignItems: "center", gap: "12px", marginBottom: "12px" }}
        >
          <label>
            <span>Anno</span>
            <input type="number" min="2000" max="2100" value={year} onChange={handleYearChange} />
          </label>
          <button type="button" onClick={handleLoadTrend} disabled={loading}>
            {loading ? "Caricamento..." : "Carica trend"}
          </button>
        </div>
      </div>
      {error && <div className="error">{error}</div>}
      {chartData.length ? (
        <>
          <ResponsiveContainer width="100%" height={300}>
            <BarChart data={chartData}>
              <XAxis dataKey="monthLabel" />
              <YAxis />
              <Tooltip />
              <Bar dataKey="value" fill="#60a5fa" />
            </BarChart>
          </ResponsiveContainer>
          {allZero && <p className="chart-empty">Nessun dato per questo anno</p>}
        </>
      ) : (
        <p className="chart-placeholder">
          Carica il trend per vedere come varia la spesa durante l&apos;anno.
        </p>
      )}
    </div>
  );
};

export default CategoryTrendChart;
