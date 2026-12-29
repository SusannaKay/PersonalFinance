import React, { useEffect, useMemo, useState } from "react";
import type { AppSettings, CategoryInfo } from "../../api";
import { SkeletonList } from "../common/Skeleton";

const TYPE_OPTIONS = [
  { value: "expense", label: "Spese" },
  { value: "income", label: "Entrate" },
  { value: "saving", label: "Risparmio" },
];

const getTypeLabel = (type?: string) => {
  const match = TYPE_OPTIONS.find((option) => option.value === type);
  return match ? match.label : type ?? "—";
};

type CategoriesSettingsPageProps = {
  categories: CategoryInfo[];
  loading: boolean;
  error: string | null;
  onCreateCategory: (label: string) => Promise<void>;
  onUpdateCategory: (categoryId: string, label: string) => Promise<void>;
  onDeleteCategory: (categoryId: string) => Promise<void>;
  paydayDay: number;
  settingsError: string | null;
  accountHolder: string;
  onSaveSettings: (changes: Partial<AppSettings>) => Promise<void>;
};

export const CategoriesSettingsPage: React.FC<CategoriesSettingsPageProps> = ({
  categories,
  loading,
  error,
  onCreateCategory,
  onUpdateCategory,
  onDeleteCategory,
  paydayDay,
  settingsError,
  accountHolder,
  onSaveSettings,
}) => {
  const [draftLabels, setDraftLabels] = useState<Record<string, string>>({});
  const [newLabel, setNewLabel] = useState("");
  const [newType, setNewType] = useState(TYPE_OPTIONS[0].value);
  const [creating, setCreating] = useState(false);
  const [savingMap, setSavingMap] = useState<Record<string, boolean>>({});
  const [deletingMap, setDeletingMap] = useState<Record<string, boolean>>({});
  const [localError, setLocalError] = useState<string | null>(null);
  const [paydayDraft, setPaydayDraft] = useState(String(paydayDay));
  const [savingPayday, setSavingPayday] = useState(false);
  const [holderDraft, setHolderDraft] = useState(accountHolder);
  const [savingHolder, setSavingHolder] = useState(false);

  const sortedCategories = useMemo(
    () => [...categories].sort((a, b) => a.label.localeCompare(b.label, "it", { sensitivity: "base" })),
    [categories]
  );

  useEffect(() => {
    setDraftLabels((prev) => {
      const next: Record<string, string> = {};
      sortedCategories.forEach((category) => {
        next[category.id] = prev[category.id] ?? category.label;
      });
      return next;
    });
  }, [sortedCategories]);

  useEffect(() => {
    setPaydayDraft(String(paydayDay));
  }, [paydayDay]);

  useEffect(() => {
    setHolderDraft(accountHolder);
  }, [accountHolder]);

  const handleSaveHolder = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setLocalError(null);
    setSavingHolder(true);
    try {
      await onSaveSettings({ account_holder: holderDraft.trim() });
    } catch (err) {
      setLocalError((err as Error).message || "Impossibile salvare il nome.");
    } finally {
      setSavingHolder(false);
    }
  };

  const handleSavePayday = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const day = Number(paydayDraft);
    if (!Number.isInteger(day) || day < 1 || day > 31) {
      setLocalError("Il giorno di paga deve essere tra 1 e 31.");
      return;
    }
    setLocalError(null);
    setSavingPayday(true);
    try {
      await onSaveSettings({ payday_day: day });
    } catch (err) {
      setLocalError((err as Error).message || "Impossibile salvare il giorno di paga.");
    } finally {
      setSavingPayday(false);
    }
  };

  const handleCreate = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const trimmed = newLabel.trim();
    if (!trimmed) {
      setLocalError("Inserisci un nome valido.");
      return;
    }
    if (sortedCategories.some((category) => category.label.toLowerCase() === trimmed.toLowerCase())) {
      setLocalError("Categoria già presente.");
      return;
    }
    setLocalError(null);
    setCreating(true);
    try {
      await onCreateCategory(trimmed);
      setNewLabel("");
      setNewType(TYPE_OPTIONS[0].value);
    } catch (err) {
      setLocalError((err as Error).message || "Impossibile creare la categoria.");
    } finally {
      setCreating(false);
    }
  };

  const handleRename = async (category: CategoryInfo) => {
    const draft = draftLabels[category.id] ?? category.label;
    const trimmed = draft.trim();
    if (!trimmed) {
      setLocalError("Inserisci un nome valido.");
      return;
    }
    if (
      sortedCategories.some(
        (target) => target.id !== category.id && target.label.toLowerCase() === trimmed.toLowerCase()
      )
    ) {
      setLocalError("Esiste già una categoria con questo nome.");
      return;
    }
    setLocalError(null);
    setSavingMap((prev) => ({ ...prev, [category.id]: true }));
    try {
      await onUpdateCategory(category.id, trimmed);
    } catch (err) {
      setLocalError((err as Error).message || "Impossibile aggiornare la categoria.");
    } finally {
      setSavingMap((prev) => {
        const next = { ...prev };
        delete next[category.id];
        return next;
      });
    }
  };

  const handleDelete = async (category: CategoryInfo) => {
    if (!window.confirm(`Eliminare la categoria “${category.label}”?`)) return;
    setLocalError(null);
    setDeletingMap((prev) => ({ ...prev, [category.id]: true }));
    try {
      await onDeleteCategory(category.id);
    } catch (err) {
      setLocalError((err as Error).message || "Impossibile eliminare la categoria.");
    } finally {
      setDeletingMap((prev) => {
        const next = { ...prev };
        delete next[category.id];
        return next;
      });
    }
  };

  const errorMessage = localError ?? error ?? settingsError;

  return (
    <section id="section-settings" className="settings-layout">
      <article className="card settings-card">
        <header className="settings-header">
          <div>
            <p className="section-label">Settings</p>
            <h3>Gestione categorie</h3>
            <p className="settings-helper">
              Qui restano solo le impostazioni tecniche. Budget, obiettivi e ricorrenze sono nella pagina Pianificazione.
            </p>
          </div>
        </header>

        <form className="settings-form payday-settings-form" onSubmit={handleSavePayday}>
          <label>
            Giorno di paga del mese
            <input
              type="number"
              min="1"
              max="31"
              step="1"
              value={paydayDraft}
              onChange={(event) => setPaydayDraft(event.target.value)}
            />
          </label>
          <p className="settings-helper payday-settings-helper">
            La dashboard userà questo giorno per il widget “Giorno di paga”. Se un mese è più corto, viene usato l’ultimo giorno disponibile.
          </p>
          <button type="submit" className="primary-button" disabled={savingPayday}>
            {savingPayday ? "Salvataggio..." : "Salva giorno di paga"}
          </button>
        </form>

        <form className="settings-form payday-settings-form" onSubmit={handleSaveHolder}>
          <label>
            Nome sul conto
            <input
              value={holderDraft}
              onChange={(event) => setHolderDraft(event.target.value)}
              placeholder="Mario Rossi"
              autoComplete="off"
            />
          </label>
          <p className="settings-helper payday-settings-helper">
            Serve a riconoscere i bonifici tra i tuoi conti, che non sono né spese né entrate. Resta su questo Mac.
          </p>
          <button type="submit" className="primary-button" disabled={savingHolder}>
            {savingHolder ? "Salvataggio..." : "Salva nome"}
          </button>
        </form>

        <form className="settings-form" onSubmit={handleCreate}>
          <label>
            Nome
            <input value={newLabel} onChange={(event) => setNewLabel(event.target.value)} placeholder="Nuova categoria" />
          </label>
          <label>
            Tipo
            <select value={newType} onChange={(event) => setNewType(event.target.value)}>
              {TYPE_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>{option.label}</option>
              ))}
            </select>
          </label>
          <button type="submit" className="primary-button" disabled={creating || !newLabel.trim()}>
            {creating ? "Creazione..." : "Crea"}
          </button>
        </form>

        {loading && !sortedCategories.length && <SkeletonList rows={6} label="Caricamento categorie…" />}
        {errorMessage && <div className="error">{errorMessage}</div>}

        {sortedCategories.length ? (
          <div className="settings-table-wrapper">
            <table className="settings-table">
              <thead>
                <tr>
                  <th>Nome categoria</th>
                  <th>Tipo</th>
                  <th>Transazioni</th>
                  <th>Azioni</th>
                </tr>
              </thead>
              <tbody>
                {sortedCategories.map((category) => {
                  const currentValue = draftLabels[category.id] ?? category.label;
                  const isSaving = Boolean(savingMap[category.id]);
                  const isDeleting = Boolean(deletingMap[category.id]);
                  const trimmedValue = currentValue.trim();
                  const hasChanged = trimmedValue !== category.label;
                  return (
                    <tr key={category.id}>
                      <td>
                        <input
                          value={currentValue}
                          onChange={(event) => setDraftLabels((prev) => ({ ...prev, [category.id]: event.target.value }))}
                          disabled={isSaving || isDeleting}
                        />
                      </td>
                      <td>{getTypeLabel(category.type)}</td>
                      <td>{category.transactions_count ?? category.usage_count ?? "—"}</td>
                      <td>
                        <div className="category-actions">
                          <button
                            type="button"
                            className="primary-button"
                            disabled={isSaving || isDeleting || !hasChanged || !trimmedValue}
                            onClick={() => handleRename(category)}
                          >
                            {isSaving ? "Salvataggio..." : "Rinomina"}
                          </button>
                          <button
                            type="button"
                            className="danger-button"
                            disabled={isSaving || isDeleting}
                            onClick={() => handleDelete(category)}
                          >
                            {isDeleting ? "Eliminazione..." : "Elimina"}
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          !loading && <p>Nessuna categoria salvata.</p>
        )}
      </article>
    </section>
  );
};
