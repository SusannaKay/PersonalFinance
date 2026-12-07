/*
 * Segnaposto di caricamento con la stessa forma del contenuto atteso.
 * Gli screen reader sentono solo l'etichetta; le forme sono decorative.
 */

const TITLE_WIDTHS = ["62%", "48%", "71%", "55%", "40%", "66%"];

type SkeletonListProps = {
  rows?: number;
  label?: string;
};

export function SkeletonList({ rows = 4, label = "Caricamento…" }: SkeletonListProps) {
  return (
    <div className="skeleton-list" role="status" aria-busy="true">
      <span className="visually-hidden">{label}</span>
      {Array.from({ length: rows }, (_, index) => (
        <div key={index} className="skeleton-row" aria-hidden>
          <span className="skeleton-line" style={{ width: TITLE_WIDTHS[index % TITLE_WIDTHS.length] }} />
          <span className="skeleton-line skeleton-line--value" />
        </div>
      ))}
    </div>
  );
}

type SkeletonBlockProps = {
  height?: number;
  label?: string;
};

export function SkeletonBlock({ height = 220, label = "Caricamento…" }: SkeletonBlockProps) {
  return (
    <div role="status" aria-busy="true">
      <span className="visually-hidden">{label}</span>
      <span className="skeleton-block" style={{ height }} aria-hidden />
    </div>
  );
}
