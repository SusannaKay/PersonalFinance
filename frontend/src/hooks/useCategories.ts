import { useCallback, useEffect, useState } from "react";
import {
  createCategory,
  deleteCategory,
  fetchCategories,
  updateCategory,
} from "../api";
import type { CategoryInfo } from "../api";

export function useCategories(apiBaseUrl: string) {
  const [categories, setCategories] = useState<CategoryInfo[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refreshCategories = useCallback(async () => {
    setLoading(true);
    try {
      const payload = await fetchCategories(apiBaseUrl);
      setCategories(payload);
      setError(null);
      return payload;
    } catch (err) {
      const message = (err as Error).message || "Impossibile caricare le categorie";
      setError(message);
      throw err;
    } finally {
      setLoading(false);
    }
  }, [apiBaseUrl]);

  useEffect(() => {
    void refreshCategories().catch(() => undefined);
  }, [refreshCategories]);

  const handleCreateCategory = useCallback(
    async (label: string) => {
      setError(null);
      try {
        await createCategory(apiBaseUrl, label);
        await refreshCategories();
      } catch (err) {
        const message = (err as Error).message || "Impossibile creare la categoria";
        setError(message);
        throw err;
      }
    },
    [apiBaseUrl, refreshCategories]
  );

  const handleUpdateCategory = useCallback(
    async (categoryId: string, label: string) => {
      setError(null);
      try {
        await updateCategory(apiBaseUrl, categoryId, label);
        await refreshCategories();
      } catch (err) {
        const message = (err as Error).message || "Impossibile aggiornare la categoria";
        setError(message);
        throw err;
      }
    },
    [apiBaseUrl, refreshCategories]
  );

  const handleDeleteCategory = useCallback(
    async (categoryId: string) => {
      setError(null);
      try {
        await deleteCategory(apiBaseUrl, categoryId);
        await refreshCategories();
      } catch (err) {
        const message = (err as Error).message || "Impossibile eliminare la categoria";
        setError(message);
        throw err;
      }
    },
    [apiBaseUrl, refreshCategories]
  );

  return {
    categories,
    loading,
    error,
    refreshCategories,
    handleCreateCategory,
    handleUpdateCategory,
    handleDeleteCategory,
  };
}
