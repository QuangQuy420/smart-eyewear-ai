"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useStableTranslator } from "@/i18n/useStableTranslator";
import { ApiError, getRecommendations } from "@/lib/api";
import { getAccessToken } from "@/lib/auth/session";
import type { PageMeta } from "@/types/api";
import type { FaceShapeTag } from "@/types/product";
import type { RecommendedProduct } from "@/types/recommendation";

interface UseRecommendationsResult {
  items: RecommendedProduct[];
  meta: PageMeta | null;
  isLoading: boolean;
  error: string | null;
  // A new function when the language changes, so an effect that depends on it asks again: the
  // server writes the reasons in the user's language.
  recommend: (faceShape: FaceShapeTag, page?: number) => Promise<void>;
}

// Action-triggered (not fetch-on-mount) — mirrors useFaceAnalysis.ts's shape, called once the
// caller knows which face shape to ask for (e.g. read from a URL query param).
export function useRecommendations(): UseRecommendationsResult {
  const t = useStableTranslator();
  const [items, setItems] = useState<RecommendedProduct[]>([]);
  const [meta, setMeta] = useState<PageMeta | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Callers (RecommendationPreview, RecommendationsPage) re-call `recommend()` whenever their
  // `faceShape` changes — a request-generation counter (bumped on every call AND on unmount)
  // stops a slower, superseded response from clobbering a newer one, and stops any response
  // from setting state after the component using this hook has unmounted.
  const latestRequestId = useRef(0);

  useEffect(() => {
    return () => {
      latestRequestId.current += 1;
    };
  }, []);

  const recommend = useCallback(async (faceShape: FaceShapeTag, page = 1) => {
    const requestId = ++latestRequestId.current;
    setIsLoading(true);
    setError(null);
    setItems([]);
    setMeta(null);
    try {
      // Optional token: logged-in users get a personalised ranking, logged-out still works.
      const response = await getRecommendations(
        faceShape,
        { page },
        getAccessToken() ?? undefined,
      );
      if (requestId !== latestRequestId.current) return;
      setItems(response.data);
      setMeta(response.meta);
    } catch (err) {
      if (requestId !== latestRequestId.current) return;
      setItems([]);
      setMeta(null);
      setError(
        err instanceof ApiError ? err.message : t("shop.recommendation.loadFailed"),
      );
    } finally {
      if (requestId === latestRequestId.current) setIsLoading(false);
    }
  }, [t]);

  return { items, meta, isLoading, error, recommend };
}
