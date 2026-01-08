import React from "react";
import { formatCurrency, formatPercentage } from "../../utils/formatting";

export type CategoryHighlight = {
  id: string;
  name: string;
  typeLabel: string;
  total: number;
  share: number;
  budget?: number;
};

type CategoriesOverviewProps = {
  categories: CategoryHighlight[];
  onViewAllCategories?: () => void;
  onCategoryClick?: (categoryId: string) => void;
};

const CategoriesOverview: React.FC<CategoriesOverviewProps> = ({
  categories,
  onViewAllCategories,
  onCategoryClick,
}) => {
  if (!categories.length) {
    return null;
  }

  const handleViewAll = () => {
    if (onViewAllCategories) {
      onViewAllCategories();
    }
  };

  return (
    <section className="card categories-overview">
      <header>
        <div>
          <p className="section-label">Category breakdown</p>
          <h3>Spese principali</h3>
        </div>
      </header>
      <div className="categories-overview-grid">
        {categories.map((category) => {
          const ratio = category.budget ? category.total / category.budget : 0;
          const progressWidth = category.budget ? Math.min(Math.max(ratio, 0), 1) * 100 : 0;
          const isOverspending = category.budget ? ratio > 1 : false;
          const statusLabel = category.budget
            ? isOverspending
              ? "Overspending"
              : "Sotto budget"
            : "Budget non impostato";

          return (
            <article
              key={category.id}
              className="category-card"
              onClick={() => onCategoryClick?.(category.id)}
              role="button"
            >
              <div className="category-card-header">
                <p className="category-card-label">{category.name}</p>
                <span className="category-card-type">{category.typeLabel}</span>
              </div>
              <p className="category-card-total">{formatCurrency(category.total)}</p>
              <p className="category-card-share">{formatPercentage(category.share)}</p>
              {category.budget && (
                <p className="category-card-budget">
                  {formatPercentage(ratio, 0)} del budget categoria
                </p>
              )}
              <div className="category-progress">
                <div className="category-progress-bar" aria-hidden>
                  <span
                    className={`category-progress-fill${
                      isOverspending ? " category-progress-fill--over" : ""
                    }`}
                    style={{ width: `${progressWidth}%` }}
                  />
                </div>
              </div>
              <p
                className={`category-status ${
                  isOverspending ? "category-status--over" : "category-status--nominal"
                }`}
              >
                {statusLabel}
              </p>
              <button className="link-button category-card-link" type="button" onClick={handleViewAll}>
                Vedi tutte le categorie
              </button>
            </article>
          );
        })}
      </div>
    </section>
  );
};

export default CategoriesOverview;
