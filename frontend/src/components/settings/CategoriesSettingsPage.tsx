import React, { useEffect, useMemo, useState } from "react";
import type { CategoryInfo } from "../../api";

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
  onLoadCategories?: () => Promise<CategoryInfo[]>;
  categoryBudgets: Record<string, number>;
  onSetCategoryBudget: (categoryId: string, budget: number | null) => void;
};

export const CategoriesSettingsPage: React.FC<CategoriesSettingsPageProps> = ({
  categories,
  loading,
  error,
  onCreateCategory,
  onUpdateCategory,
  onDeleteCategory,
  onLoadCategories,
  categoryBudgets,
  onSetCategoryBudget,
}) => {
  const [draftLabels, setDraftLabels] = useState<Record<string, string>>({});
  const [newLabel, setNewLabel] = useState("");
  const [newType, setNewType] = useState(TYPE_OPTIONS[0].value);
  const [creating, setCreating] = useState(false);
  const [savingMap, setSavingMap] = useState<Record<string, boolean>>({});
  const [deletingMap, setDeletingMap] = useState<Record<string, boolean>>({});
  const [localError, setLocalError] = useState<string | null>(null);
  const [budgetDrafts, setBudgetDrafts] = useState<Record<string, string>>({});

  const sortedCategories = useMemo(
    () =>
      [...categories].sort((a, b) =>
        a.label.localeCompare(b.label, "it", { sensitivity: "base" })
      ),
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
    if (!onLoadCategories) {
      return;
    }
    void onLoadCategories();
  }, [onLoadCategories]);

  const handleCreate = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const trimmed = newLabel.trim();
    if (!trimmed) {
      setLocalError("Inserisci un nome valido.");
      return;
    }
    const exists = sortedCategories.some(
      (category) => category.label.toLowerCase() === trimmed.toLowerCase()
    );
    if (exists) {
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
      const message =
        (err as Error).message || "Impossibile creare la categoria.";
      setLocalError(message);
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
    const exists = sortedCategories.some(
      (target) =>
        target.id !== category.id &&
        target.label.toLowerCase() === trimmed.toLowerCase()
    );
    if (exists) {
      setLocalError("Esiste già una categoria con questo nome.");
      return;
    }
    setLocalError(null);
    setSavingMap((prev) => ({ ...prev, [category.id]: true }));
    try {
      await onUpdateCategory(category.id, trimmed);
      setDraftLabels((prev) => {
        const next = { ...prev };
        delete next[category.id];
        return next;
      });
    } catch (err) {
      const message =
        (err as Error).message || "Impossibile aggiornare la categoria.";
      setLocalError(message);
    } finally {
      setSavingMap((prev) => {
        const next = { ...prev };
        delete next[category.id];
        return next;
      });
    }
  };

  const handleDelete = async (category: CategoryInfo) => {
    const confirmed = window.confirm(`Eliminare la categoria “${category.label}”?`);
    if (!confirmed) {
      return;
    }
    setLocalError(null);
    setDeletingMap((prev) => ({ ...prev, [category.id]: true }));
    try {
      await onDeleteCategory(category.id);
      setDraftLabels((prev) => {
        const next = { ...prev };
        delete next[category.id];
        return next;
      });
    } catch (err) {
      const message =
        (err as Error).message || "Impossibile eliminare la categoria.";
      setLocalError(message);
    } finally {
      setDeletingMap((prev) => {
        const next = { ...prev };
        delete next[category.id];
        return next;
      });
    }
  };

  const errorMessage = localError ?? error;

  const handleBudgetCommit = (categoryId: string, rawValue: string) => {
    const trimmed = rawValue.trim();
    const existing = categoryBudgets[categoryId];
    if (trimmed === "") {
      if (existing === undefined) {
        setBudgetDrafts((prev) => {
          const next = { ...prev };
          delete next[categoryId];
          return next;
        });
        return;
      }
      onSetCategoryBudget(categoryId, null);
      setBudgetDrafts((prev) => {
        const next = { ...prev };
        delete next[categoryId];
        return next;
      });
      return;
    }
    const parsed = Number(trimmed);
    if (!Number.isFinite(parsed) || parsed < 0) {
      return;
    }
    if (existing === parsed) {
      setBudgetDrafts((prev) => {
        const next = { ...prev };
        delete next[categoryId];
        return next;
      });
      return;
    }
    onSetCategoryBudget(categoryId, parsed);
    setBudgetDrafts((prev) => {
      const next = { ...prev };
      delete next[categoryId];
      return next;
    });
  };

  return (
    <section id="section-settings" className="card settings-card">
      <header className="settings-header">
        <div>
          <p className="section-label">Settings</p>
          <h3>Gestione categorie</h3>
        </div>
      </header>

      <form className="settings-form" onSubmit={handleCreate}>
        <label>
          Nome
          <input
            type="text"
            value={newLabel}
            onChange={(event) => setNewLabel(event.target.value)}
            placeholder="Nuova categoria"
          />
        </label>
        <label>
          Tipo
          <select value={newType} onChange={(event) => setNewType(event.target.value)}>
            {TYPE_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>
        <button
          type="submit"
          className="primary-button"
          disabled={creating || !newLabel.trim()}
        >
          {creating ? "Creazione..." : "Crea"}
        </button>
      </form>

      {(loading && !sortedCategories.length) && <p>Caricamento categorie...</p>}
      {errorMessage && <div className="error">{errorMessage}</div>}

      {sortedCategories.length ? (
        <div className="settings-table-wrapper">
          <table className="settings-table">
            <thead>
            <tr>
              <th>Nome categoria</th>
              <th>Tipo</th>
              <th>Budget</th>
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
                      type="text"
                      value={currentValue}
                      onChange={(event) =>
                        setDraftLabels((prev) => ({ ...prev, [category.id]: event.target.value }))
                      }
                      disabled={isSaving || isDeleting}
                    />
                  </td>
                  <td>{getTypeLabel(category.type)}</td>
                  <td>
                    <input
                      type="number"
                      min="0"
                      step="10"
                      value={
                        budgetDrafts[category.id] ??
                        (categoryBudgets[category.id] !== undefined
                          ? String(categoryBudgets[category.id])
                          : "")
                      }
                      onChange={(event) =>
                        setBudgetDrafts((prev) => ({
                          ...prev,
                          [category.id]: event.target.value,
                        }))
                      }
                      onBlur={(event) => handleBudgetCommit(category.id, event.target.value)}
                      onKeyDown={(event) => {
                        if (event.key === "Enter") {
                          event.preventDefault();
                          handleBudgetCommit(category.id, event.currentTarget.value);
                        }
                      }}
                      placeholder="—"
                    />
                  </td>
                  <td>
                    {category.transactions_count ?? category.usage_count ?? "—"}
                  </td>
                  <td>
                    <div className="category-actions">
                      <button
                        type="button"
                        className="primary-button"
                        disabled={
                          isSaving || isDeleting || !hasChanged || !trimmedValue
                        }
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
    </section>
  );
};
