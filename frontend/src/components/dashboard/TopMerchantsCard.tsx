import React, { useMemo, useState } from "react";
import { formatCurrency } from "../../utils/formatting";

export type MerchantOverview = {
  name: string;
  totalAmount: number;
  transactionCount: number;
};

type TopMerchantsCardProps = {
  merchants: MerchantOverview[];
  onOpenTransactions?: () => void;
};

const TopMerchantsCard: React.FC<TopMerchantsCardProps> = ({
  merchants,
  onOpenTransactions,
}) => {
  const [sortMode, setSortMode] = useState<"amount" | "count">("amount");

  const sortedMerchants = useMemo(() => {
    const copy = [...merchants];
    return copy.sort((a, b) => {
      if (sortMode === "amount") {
        return b.totalAmount - a.totalAmount;
      }
      return b.transactionCount - a.transactionCount;
    });
  }, [merchants, sortMode]);

  const rows = sortedMerchants.slice(0, 5);
  const handleOpenTransactions = onOpenTransactions ?? (() => {});

  return (
    <section className="card top-merchants-card">
      <header>
        <div>
          <p className="section-label">Highlights</p>
          <h3>Top merchants</h3>
        </div>
        <div className="top-merchants-header">
          <select
            value={sortMode}
            onChange={(e) => setSortMode(e.target.value as "amount" | "count")}
            className="top-merchants-select"
          >
            <option value="amount">per spesa</option>
            <option value="count">per transazioni</option>
          </select>
        </div>
      </header>
      <div className="top-merchants-list">
        {rows.length ? (
          rows.map((merchant) => (
            <div key={merchant.name} className="top-merchant-row">
              <div className="top-merchant-info">
                <span className="top-merchant-name">{merchant.name}</span>
                <span className="top-merchant-detail">
                  {formatCurrency(merchant.totalAmount)} · {merchant.transactionCount}{" "}
                  {merchant.transactionCount === 1 ? "transazione" : "transazioni"}
                </span>
              </div>
              <span className="top-merchant-amount">
                {formatCurrency(merchant.totalAmount)}
              </span>
            </div>
          ))
        ) : (
          <p className="summary-empty">Nessun merchant per il mese selezionato.</p>
        )}
      </div>
      <button
        className="link-button top-merchants-link"
        type="button"
        onClick={handleOpenTransactions}
      >
        Apri feed transazioni
      </button>
    </section>
  );
};

export default TopMerchantsCard;
