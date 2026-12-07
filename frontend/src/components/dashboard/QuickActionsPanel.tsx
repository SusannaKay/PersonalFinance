import React from "react";
import { formatPercentage } from "../../utils/formatting";

type ColumnMappingField = {
  field: string;
  label: string;
  required: boolean;
  current_column: string | null;
  needs_selection: boolean;
};

type ColumnMappingSetup = {
  filename: string;
  signature: string;
  columns: string[];
  mapping: Record<string, string>;
  fields: ColumnMappingField[];
  missing_fields: string[];
};

type QuickActionsPanelProps = {
  handleFileChange: (event: React.ChangeEvent<HTMLInputElement>) => void;
  handleSubmit: (event: React.FormEvent<HTMLFormElement>) => Promise<void>;
  files: File[];
  loading: boolean;
  error: string | null;
  columnMappingSetups?: ColumnMappingSetup[];
  columnMappings?: Record<string, Record<string, string>>;
  onColumnMappingChange?: (signature: string, field: string, value: string) => void;
  data: {
    total_transactions: number;
    readable_ratio: number;
  } | null;
};

const QuickActionsPanel: React.FC<QuickActionsPanelProps> = ({
  handleFileChange,
  handleSubmit,
  files,
  loading,
  error,
  columnMappingSetups = [],
  columnMappings = {},
  onColumnMappingChange,
  data,
}) => {
  const needsMappingSetup = columnMappingSetups.length > 0;

  return (
    <section className="card quick-actions-panel">
      <header>
        <div>
          <p className="section-label">Azioni rapide</p>
          <h3>Ingestion e revisione</h3>
        </div>
      </header>
      <div className="quick-actions-grid quick-actions-grid--single">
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

            {needsMappingSetup && (
              <div className="column-mapping-setup" style={{ display: "grid", gap: "14px" }}>
                <div>
                  <h4 style={{ marginBottom: "4px" }}>Setup colonne richiesto</h4>
                  <p className="summary-empty">
                    Questo formato di estratto non è ancora completo: scegli a cosa corrisponde ogni colonna.
                    Puoi lasciare “Non presente” per campi opzionali come Conto.
                  </p>
                </div>
                {columnMappingSetups.map((setup) => (
                  <article key={setup.signature} className="insight-recap-card">
                    <h4>{setup.filename}</h4>
                    <p className="summary-empty">Colonne trovate: {setup.columns.join(", ")}</p>
                    <div style={{ display: "grid", gap: "10px", marginTop: "10px" }}>
                      {setup.fields.map((field) => {
                        const selected = columnMappings[setup.signature]?.[field.field] ?? field.current_column ?? "";
                        return (
                          <label key={field.field} style={{ display: "grid", gap: "4px" }}>
                            <span>
                              {field.label} {field.required ? "*" : "(opzionale)"}
                            </span>
                            <select
                              value={selected}
                              required={field.required}
                              onChange={(event) =>
                                onColumnMappingChange?.(setup.signature, field.field, event.target.value)
                              }
                            >
                              <option value="">Non presente / salta</option>
                              {setup.columns.map((column) => (
                                <option key={column} value={column}>
                                  {column}
                                </option>
                              ))}
                            </select>
                          </label>
                        );
                      })}
                    </div>
                  </article>
                ))}
              </div>
            )}

            <button type="submit" disabled={loading}>
              {loading
                ? "Elaborazione..."
                : needsMappingSetup
                  ? "Salva setup e importa"
                  : "Pulisci estratti"}
            </button>
            {error && <p className="form-error">{error}</p>}
            {!error && data && !loading && (
              <p className="form-success">
                Pulizia completata: {data.total_transactions} transazioni ({formatPercentage(data.readable_ratio)} leggibili).
              </p>
            )}
          </form>
        </div>
      </div>
    </section>
  );
};

export default QuickActionsPanel;
