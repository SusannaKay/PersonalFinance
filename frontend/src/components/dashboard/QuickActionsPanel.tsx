import React from "react";
import { formatPercentage } from "../../utils/formatting";

type QuickActionsPanelProps = {
  handleFileChange: (event: React.ChangeEvent<HTMLInputElement>) => void;
  handleSubmit: (event: React.FormEvent<HTMLFormElement>) => Promise<void>;
  files: File[];
  loading: boolean;
  error: string | null;
  data: {
    total_transactions: number;
    readable_ratio: number;
  } | null;
  onOpenTransactionsFeed?: () => void;
  onNavigateToSettings?: () => void;
};

const QuickActionsPanel: React.FC<QuickActionsPanelProps> = ({
  handleFileChange,
  handleSubmit,
  files,
  loading,
  error,
  data,
  onOpenTransactionsFeed,
  onNavigateToSettings,
}) => (
  <section className="card quick-actions-panel">
    <header>
      <div>
        <p className="section-label">Azioni rapide</p>
        <h3>Ingestion e revisione</h3>
      </div>
    </header>
    <div className="quick-actions-grid">
      <div className="quick-action-block">
        <h4>Carica estratti bancari</h4>
        <p>
          Trascina qui CSV/XLS per pulire merchant e aggiornare il dashboard in pochi secondi.
        </p>
        <form onSubmit={handleSubmit} className="upload-form quick-upload-form">
          <label className="upload-input">
            <span>Seleziona file</span>
            <input type="file" multiple accept=".csv,.xls,.xlsx" onChange={handleFileChange} />
          </label>
          {files.length > 0 && (
            <ul className="upload-file-list">
              {files.map((file) => (
                <li key={file.name}>{file.name}</li>
              ))}
            </ul>
          )}
          <button type="submit" disabled={loading}>
            {loading ? "Elaborazione..." : "Pulisci estratti"}
          </button>
          {error && <p className="form-error">{error}</p>}
          {!error && data && !loading && (
            <p className="form-success">
              Pulizia completata: {data.total_transactions} transazioni ({formatPercentage(data.readable_ratio)} leggibili).
            </p>
          )}
        </form>
      </div>
      <div className="quick-action-block">
        <h4>Passi successivi</h4>
        <p>Rivedi il feed per categoria o aggiorna le categorie per affinare le analisi.</p>
        <div className="quick-actions-footer">
          {onOpenTransactionsFeed && (
            <button type="button" className="link-button" onClick={onOpenTransactionsFeed}>
              Apri feed per categoria
            </button>
          )}
          {onNavigateToSettings && (
            <button type="button" className="ghost-button" onClick={onNavigateToSettings}>
              Gestisci categorie
            </button>
          )}
        </div>
      </div>
    </div>
  </section>
);

export default QuickActionsPanel;
