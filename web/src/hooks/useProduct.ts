"use client";

import { useEffect, useRef, useState } from "react";
import { useStableTranslator } from "@/i18n/useStableTranslator";
import { ApiError, getProductById, getProductBySlug, type ProductReadOptions } from "@/lib/api";
import type { Product } from "@/types/product";

interface UseProductResult {
  product: Product | null;
  isLoading: boolean;
  error: string | null;
}

// `key: null` covers pages that may not have a product chosen yet (e.g. the camera-first
// try-on landing state) — skips the fetch entirely rather than making the caller
// conditionally call this hook, which Rules of Hooks doesn't allow.
// `optionsKey` lists the fetch options as a primitive, so a change of token / flag refetches.
function useProductResource(
  key: string | null,
  fetchProduct: (key: string) => Promise<Product>,
  optionsKey = "",
): UseProductResult {
  const t = useStableTranslator();
  const [product, setProduct] = useState<Product | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const resourceKey = `${key}|${optionsKey}`;
  const loadedKeyRef = useRef<string | null>(null);

  useEffect(() => {
    // No key yet (camera-first try-on landing state) — nothing to fetch. `product`/`error`
    // already default to null and no current caller reads `isLoading` while key is null (see
    // TryOnPage's `activeSlug &&` guards), so there's nothing to reset here.
    if (key === null) return;
    // A product comes with its text in both languages, so after a change of language only a failed
    // load runs again (its message is in the old language).
    if (loadedKeyRef.current === resourceKey) return;

    let cancelled = false;

    async function run() {
      loadedKeyRef.current = null;
      setIsLoading(true);
      setError(null);
      try {
        const result = await fetchProduct(key as string);
        if (!cancelled) {
          setProduct(result);
          loadedKeyRef.current = resourceKey;
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof ApiError ? err.message : t("common.errors.loadProduct"));
        }
      } finally {
        if (!cancelled) setIsLoading(false);
      }
    }

    void run();

    return () => {
      cancelled = true;
    };
    // fetchProduct is one of the module-level api functions below, bound to the options that
    // `optionsKey` mirrors, so only the key, those options and the language can change.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [resourceKey, t]);

  return { product, isLoading, error };
}

// Fetches by uuid — admin pages and cart flows, which hold real product ids. Admin pages pass
// `{ token, includeAllStatuses: true }` so DRAFT / ARCHIVED products load too.
export function useProduct(
  id: string | null,
  options: ProductReadOptions = {},
): UseProductResult {
  const { token, includeAllStatuses } = options;
  return useProductResource(
    id,
    (key) => getProductById(key, { token, includeAllStatuses }),
    `${token ?? ""}|${includeAllStatuses ? "all" : ""}`,
  );
}

// Fetches by slug, for the public shop routes (`/products/[slug]`).
export function useProductBySlug(slug: string | null): UseProductResult {
  return useProductResource(slug, getProductBySlug);
}
