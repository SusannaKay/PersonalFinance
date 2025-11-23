import React from "react";

type BreakdownItem = {
  label: string;
  amount: string;
  color?: string;
};

export type Breakdown = {
  title: string;
  total: string;
  items: BreakdownItem[];
  donutStyle: string;
};

export type CategoryBreakdownsRowProps = {
  incomeBreakdown: Breakdown;
  expenseBreakdown: Breakdown;
  savingsBreakdown: Breakdown;
};

const CategoryBreakdownsRow: React.FC<CategoryBreakdownsRowProps> = ({
  incomeBreakdown,
  expenseBreakdown,
  savingsBreakdown,
}) => {
  const breakdowns = [incomeBreakdown, expenseBreakdown, savingsBreakdown];

  return (
    <section id="section-actuals" className="chart-grid">
      {breakdowns.map((breakdown) => (
        <article key={breakdown.title} className="card donut-card">
          <header>
            <p className="section-label">Category breakdown</p>
            <h3>{breakdown.title}</h3>
          </header>
          {breakdown.items.length ? (
            <div className="donut-layout">
              <div className="donut" style={{ background: breakdown.donutStyle }}>
                <div className="donut-inner">
                  <p>{breakdown.total}</p>
                  <span>Totale</span>
                </div>
              </div>
              <ul>
                {breakdown.items.map((item) => (
                  <li key={item.label}>
                    <span
                      className="legend-dot"
                      style={{ backgroundColor: item.color ?? "#cbd5f5" }}
                    />
                    <div>
                      <p>{item.label}</p>
                      <small>{item.amount}</small>
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          ) : (
            <p>Nessun dato disponibile.</p>
          )}
        </article>
      ))}
    </section>
  );
};

export default CategoryBreakdownsRow;
