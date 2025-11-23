import React from "react";
import { formatCurrency } from "../../utils/formatting";

export type MerchantOverview = {
  name: string;
  total: string | number;
  transactions: number;
};

type TopMerchantsCardProps = {
  merchants: MerchantOverview[];
  onOpenTransactions?: () => void;
};

const TopMerchantsCard: React.FC<TopMerchantsCardProps> = ({
  merchants,
  onOpenTransactions,
}) => {
  const rows = merchants.slice(0, 5);
  const handleOpenTransactions = onOpenTransactions ?? (() => {});

  return (
    <section className="card top-merchants-card">
      <header>
        <div>
          <p className="section-label">Highlights</p>
          <h3>Top merchants</h3>
        </div>
      </header>
      <div className="top-merchants-list">
        {rows.length ? (
          rows.map((merchant) => (
            <div key={merchant.name} className="top-merchant-row">
              <div className="top-merchant-info">
                <span className="top-merchant-name">{merchant.name}</span>
                <span className="top-merchant-detail">
                  {merchant.transactions} transazione
                  {merchant.transactions !== 1 ? "i" : ""}
                </span>
              </div>
              <span className="top-merchant-amount">
                {typeof merchant.total === "number"
                  ? formatCurrency(merchant.total)
                  : merchant.total}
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
