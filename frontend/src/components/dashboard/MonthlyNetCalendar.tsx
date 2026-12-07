import React, { useMemo, useState } from "react";
import { formatCurrency, MONTH_LABELS } from "../../utils/formatting";

export type DailyNetAmount = {
  date: string;
  amount: number;
};

type MonthlyNetCalendarProps = {
  year: number;
  month: number;
  dailyNet: DailyNetAmount[];
  onPreviousMonth?: () => void;
  onNextMonth?: () => void;
  onSelectDate?: (date: string) => void;
};

const WEEKDAYS = ["LUN", "MAR", "MER", "GIO", "VEN", "SAB", "DOM"];

const formatDailyAmount = (amount: number) => `${amount > 0 ? "+" : ""}${formatCurrency(amount)}`;

// Le celle sono strette: euro interi (e "k" oltre i mille). L'importo esatto
// resta nel tooltip, nell'etichetta accessibile e nel dettaglio del giorno.
const compactFormatter = new Intl.NumberFormat("it-IT", { maximumFractionDigits: 0 });
const thousandsFormatter = new Intl.NumberFormat("it-IT", { maximumFractionDigits: 1 });
const formatCompactDailyAmount = (amount: number) => {
  const rounded = Math.round(amount);
  if (rounded === 0) return "0 €";
  const sign = rounded > 0 ? "+" : "-";
  const abs = Math.abs(rounded);
  const value = abs >= 1000 ? `${thousandsFormatter.format(abs / 1000)}k` : compactFormatter.format(abs);
  return `${sign}${value}\u00a0€`;
};

export const MonthlyNetCalendar: React.FC<MonthlyNetCalendarProps> = ({
  year,
  month,
  dailyNet,
  onPreviousMonth,
  onNextMonth,
  onSelectDate,
}) => {
  const today = new Date();
  const todayKey = today.toISOString().slice(0, 10);
  const monthIndex = month - 1;

  // Direzione dell'ultimo cambio mese: la griglia entra dal lato della freccia.
  const monthOrdinal = year * 12 + monthIndex;
  const [shownMonth, setShownMonth] = useState({ ordinal: monthOrdinal, direction: null as "next" | "previous" | null });
  if (shownMonth.ordinal !== monthOrdinal) {
    setShownMonth({ ordinal: monthOrdinal, direction: monthOrdinal > shownMonth.ordinal ? "next" : "previous" });
  }
  const direction = shownMonth.direction ?? undefined;

  const dailyMap = useMemo(() => {
    const map = new Map<string, number>();
    dailyNet.forEach((item) => {
      map.set(item.date.slice(0, 10), item.amount);
    });
    return map;
  }, [dailyNet]);

  const days = useMemo(() => {
    const firstDay = new Date(year, monthIndex, 1);
    const daysInMonth = new Date(year, month, 0).getDate();
    const mondayBasedStart = (firstDay.getDay() + 6) % 7;
    const cells: Array<{ key: string; day: number | null; dateKey?: string; amount?: number }> = [];

    for (let i = 0; i < mondayBasedStart; i += 1) {
      cells.push({ key: `empty-${i}`, day: null });
    }

    for (let day = 1; day <= daysInMonth; day += 1) {
      const dateKey = `${year}-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
      cells.push({ key: dateKey, day, dateKey, amount: dailyMap.get(dateKey) ?? 0 });
    }

    return cells;
  }, [dailyMap, month, monthIndex, year]);

  return (
    <section className="month-net-calendar" aria-label="Calendario netto giornaliero">
      <header className="month-net-calendar__header">
        <button type="button" className="calendar-arrow" onClick={onPreviousMonth} aria-label="Mese precedente">
          ‹
        </button>
        <h3 key={`title-${monthOrdinal}`} data-direction={direction} aria-live="polite">
          {MONTH_LABELS[monthIndex]} {year}
        </h3>
        <button type="button" className="calendar-arrow" onClick={onNextMonth} aria-label="Mese successivo">
          ›
        </button>
      </header>

      <div className="month-net-calendar__weekdays" aria-hidden>
        {WEEKDAYS.map((weekday) => (
          <span key={weekday}>{weekday}</span>
        ))}
      </div>

      <div key={`grid-${monthOrdinal}`} className="month-net-calendar__grid" data-direction={direction}>
        {days.map((cell) => {
          if (!cell.day) {
            return <span key={cell.key} className="calendar-day calendar-day--empty" />;
          }
          const amount = cell.amount ?? 0;
          const amountClass = amount > 0 ? "positive" : amount < 0 ? "negative" : "neutral";
          const isToday = cell.dateKey === todayKey;
          return (
            <button
              key={cell.key}
              type="button"
              className={`calendar-day${isToday ? " calendar-day--today" : ""}`}
              onClick={() => cell.dateKey && onSelectDate?.(cell.dateKey)}
              aria-label={`Apri transazioni del ${cell.dateKey}: ${formatDailyAmount(amount)}`}
              title={formatDailyAmount(amount)}
            >
              <span className="calendar-day__number">{cell.day}</span>
              <span className={`calendar-day__amount calendar-day__amount--${amountClass}`} aria-hidden>
                {formatCompactDailyAmount(amount)}
              </span>
            </button>
          );
        })}
      </div>
    </section>
  );
};

export default MonthlyNetCalendar;
