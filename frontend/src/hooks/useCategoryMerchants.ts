import { useCallback, useState } from "react";
import { fetchCategoryMerchants, reassignMerchantCategory } from "../api";
import type { CategoryMerchant, MonthlyCategorySummary } from "../api";

export function useCategoryMerchants(
  apiBaseUrl: string,
  year: number,
  month: number,
  onReassigned?: () => unknown
) {
  const [selectedCategory, setSelectedCategory] = useState<MonthlyCategorySummary | null>(null);
  const [categoryMerchants, setCategoryMerchants] = useState<CategoryMerchant[]>([]);
  const [categoryMerchantsLoading, setCategoryMerchantsLoading] = useState(false);
  const [categoryMerchantsError, setCategoryMerchantsError] = useState<string | null>(null);
  const [reassignSelections, setReassignSelections] = useState<Record<string, string>>({});
  const [reassigningMerchant, setReassigningMerchant] = useState<string | null>(null);
  const [reassignError, setReassignError] = useState<string | null>(null);

  const loadCategoryMerchants = useCallback(
    async (categoryId: string) => {
      setCategoryMerchantsError(null);
      setCategoryMerchants([]);
      setCategoryMerchantsLoading(true);
      try {
        const result = await fetchCategoryMerchants(apiBaseUrl, year, month, categoryId);
        setCategoryMerchants(result.merchants);
      } catch (err) {
        setCategoryMerchantsError((err as Error).message);
      } finally {
        setCategoryMerchantsLoading(false);
      }
    },
    [apiBaseUrl, year, month]
  );

  const handleCategorySelect = useCallback(
    (category: MonthlyCategorySummary) => {
      setSelectedCategory(category);
      void loadCategoryMerchants(category.category_id);
    },
    [loadCategoryMerchants]
  );

  const handleReassignSelectionChange = useCallback((merchant: string, categoryId: string) => {
    setReassignSelections((prev) => ({ ...prev, [merchant]: categoryId }));
  }, []);

  const handleReassign = useCallback(
    async (merchant: string) => {
      const nextCategory = reassignSelections[merchant];
      if (!nextCategory) {
        return;
      }
      setReassignError(null);
      setReassigningMerchant(merchant);
      try {
        await reassignMerchantCategory(apiBaseUrl, merchant, nextCategory);
        setCategoryMerchants((prev) =>
          prev.filter((merchantRow) => merchantRow.merchant_clean !== merchant)
        );
        setReassignSelections((prev) => {
          const next = { ...prev };
          delete next[merchant];
          return next;
        });
        await Promise.all([
          selectedCategory ? loadCategoryMerchants(selectedCategory.category_id) : Promise.resolve(),
          Promise.resolve(onReassigned?.()),
        ]);
      } catch (err) {
        setReassignError((err as Error).message);
      } finally {
        setReassigningMerchant(null);
      }
    },
    [apiBaseUrl, reassignSelections, selectedCategory, loadCategoryMerchants, onReassigned]
  );

  const resetSelection = useCallback(() => {
    setSelectedCategory(null);
    setCategoryMerchants([]);
    setCategoryMerchantsError(null);
  }, []);

  return {
    selectedCategory,
    categoryMerchants,
    categoryMerchantsLoading,
    categoryMerchantsError,
    reassignSelections,
    reassigningMerchant,
    reassignError,
    handleCategorySelect,
    handleReassignSelectionChange,
    handleReassign,
    resetSelection,
  };
}
