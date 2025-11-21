import React, { useCallback, useEffect, useMemo, useState } from "react";
import type { CategoryInfo } from "../api";
import { createCategory, deleteCategory, updateCategory } from "../api";

type CategoryManagerProps = {
  apiBaseUrl: string;
  categories: CategoryInfo[];
  errorMessage?: string | null;
  onRefreshCategories: () => Promise<void>;
  onError?: (message: string | null) => void;
};

const CategoryManager: React.FC<CategoryManagerProps> = ({
  apiBaseUrl,
  categories,
  errorMessage,
  onRefreshCategories,
  onError,
}) => {
  const [draftLabels, setDraftLabels] = useState<Record<string, string>>({});
  const [newLabel, setNewLabel] = useState("");
  const [initialLoading, setInitialLoading] = useState(false);
  const [adding, setAdding] = useState(false);
  const [savingMap, setSavingMap] = useState<Record<string, boolean>>({});
  const [deletingMap, setDeletingMap] = useState<Record<string, boolean>>({});
  const [localError, setLocalError] = useState<string | null>(null);

  const sortedCategories = useMemo(
    () =>
      [...categories].sort((a, b) =>
        a.label.localeCompare(b.label, "it", { sensitivity: "base" })
      ),
    [categories]
  );

  const reloadCategories = useCallback(async () => {
    try {
      await onRefreshCategories();
      setLocalError(null);
    } catch (err) {
      const message =
        (err as Error).message || "Impossibile caricare le categorie";
      setLocalError(message);
      onError?.(message);
    }
  }, [onRefreshCategories, onError]);

  useEffect(() => {
    let cancelled = false;
    const boot = async () => {
      setInitialLoading(true);
      try {
        await reloadCategories();
      } finally {
        if (!cancelled) {
          setInitialLoading(false);
        }
      }
    };
    void boot();
    return () => {
      cancelled = true;
    };
  }, [reloadCategories]);

  useEffect(() => {
    setDraftLabels((prev) => {
      const next: Record<string, string> = {};
      sortedCategories.forEach((cat) => {
        next[cat.id] = Object.prototype.hasOwnProperty.call(prev, cat.id)
          ? prev[cat.id]
          : cat.label;
      });
      return next;
    });
  }, [sortedCategories]);

  const handleDraftChange = (categoryId: string, value: string) => {
    setDraftLabels((prev) => ({ ...prev, [categoryId]: value }));
  };

  const handleCreate = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const trimmed = newLabel.trim();
    if (!trimmed) {
      setLocalError("Inserisci un'etichetta valida.");
      return;
    }
    const exists = sortedCategories.some(
      (cat) => cat.label.toLowerCase() === trimmed.toLowerCase()
    );
    if (exists) {
      setLocalError("Categoria già presente.");
      return;
    }
    setAdding(true);
    setLocalError(null);
    try {
      await createCategory(apiBaseUrl, trimmed);
      setNewLabel("");
      await reloadCategories();
    } catch (err) {
      const message =
        (err as Error).message || "Impossibile creare la categoria.";
      setLocalError(message);
      onError?.(message);
    } finally {
      setAdding(false);
    }
  };

  const handleSave = async (categoryId: string) => {
    const currentValue = draftLabels[categoryId] ?? "";
    const trimmed = currentValue.trim();
    if (!trimmed) {
      setLocalError("Inserisci un'etichetta valida.");
      return;
    }
    const exists = sortedCategories.some(
      (cat) =>
        cat.id !== categoryId &&
        cat.label.toLowerCase() === trimmed.toLowerCase()
    );
    if (exists) {
      setLocalError("Esiste già una categoria con questo nome.");
      return;
    }
    setLocalError(null);
    setSavingMap((prev) => ({ ...prev, [categoryId]: true }));
    try {
      await updateCategory(apiBaseUrl, categoryId, trimmed);
      setDraftLabels((prev) => {
        const next = { ...prev };
        delete next[categoryId];
        return next;
      });
      await reloadCategories();
    } catch (err) {
      const message =
        (err as Error).message || "Impossibile aggiornare la categoria.";
      setLocalError(message);
      onError?.(message);
    } finally {
      setSavingMap((prev) => {
        const next = { ...prev };
        delete next[categoryId];
        return next;
      });
    }
  };

  const handleDelete = async (category: CategoryInfo) => {
    const shouldDelete = window.confirm(
      `Eliminare la categoria “${category.label}”?`
    );
    if (!shouldDelete) {
      return;
    }
    setDeletingMap((prev) => ({ ...prev, [category.id]: true }));
    try {
      await deleteCategory(apiBaseUrl, category.id);
      setDraftLabels((prev) => {
        const next = { ...prev };
        delete next[category.id];
        return next;
      });
      await reloadCategories();
    } catch (err) {
      const message =
        (err as Error).message || "Impossibile eliminare la categoria.";
      setLocalError(message);
      onError?.(message);
    } finally {
      setDeletingMap((prev) => {
        const next = { ...prev };
        delete next[category.id];
        return next;
      });
    }
  };

  const errorText = localError || errorMessage || null;

  return (
    <div className="category-manager">
      <form className="category-manager-new" onSubmit={handleCreate}>
        <input
          type="text"
          value={newLabel}
          onChange={(event) => setNewLabel(event.target.value)}
          placeholder="Nuova categoria"
          disabled={initialLoading}
        />
        <button
          type="submit"
          className="primary-button"
          disabled={adding || !newLabel.trim() || initialLoading}
        >
          {adding ? "Aggiunta..." : "Aggiungi"}
        </button>
      </form>

      {errorText && <div className="error">{errorText}</div>}

      {initialLoading && !sortedCategories.length ? (
        <p>Caricamento categorie...</p>
      ) : sortedCategories.length ? (
        <ul className="category-manager-list">
          {sortedCategories.map((category) => {
            const currentValue = draftLabels[category.id] ?? category.label;
            const trimmed = currentValue.trim();
            const isSaving = Boolean(savingMap[category.id]);
            const isDeleting = Boolean(deletingMap[category.id]);
            const hasChanged = trimmed !== category.label;
            return (
              <li key={category.id} className="category-row">
                <input
                  type="text"
                  value={currentValue}
                  onChange={(event) =>
                    handleDraftChange(category.id, event.target.value)
                  }
                  disabled={isSaving || isDeleting}
                />
                <div className="category-row-actions">
                  <button
                    type="button"
                    className="primary-button"
                    disabled={!hasChanged || !trimmed || isSaving || isDeleting}
                    onClick={() => handleSave(category.id)}
                  >
                    {isSaving ? "Salvataggio..." : "Salva"}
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
              </li>
            );
          })}
        </ul>
      ) : (
        <p>Nessuna categoria salvata.</p>
      )}
    </div>
  );
};

export default CategoryManager;
