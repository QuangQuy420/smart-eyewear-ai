"use client";

import { useState } from "react";
import { useLocalizedState } from "@/i18n/useLocalizedState";
import { useStableTranslator } from "@/i18n/useStableTranslator";
import { ApiError, analyzeFace } from "@/lib/api";
import { getAccessToken } from "@/lib/auth/session";
import type { FaceAnalysisResult } from "@/types/face";

interface UseFaceAnalysisResult {
  result: FaceAnalysisResult | null;
  isLoading: boolean;
  error: string | null;
  analyze: (file: File) => Promise<void>;
  // Drops a failed analysis' error, e.g. when the user opens a history item instead.
  clearError: () => void;
}

// Action-triggered (not fetch-on-mount like useProduct) — analyze() runs on file select.
export function useFaceAnalysis(): UseFaceAnalysisResult {
  const t = useStableTranslator();
  const [result, setResult] = useState<FaceAnalysisResult | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useLocalizedState<string | null>(null);

  async function analyze(file: File) {
    const token = getAccessToken();
    if (!token) {
      setResult(null);
      setError(t("shop.face.logInRequired"));
      return;
    }

    setIsLoading(true);
    setError(null);
    // Clear the previous result up front — otherwise, while a second photo is being
    // analyzed, the page would keep showing the FIRST photo's result next to the
    // freshly-selected local preview until the new request resolves.
    setResult(null);
    try {
      const analysis = await analyzeFace(file, token);
      setResult(analysis);
    } catch (err) {
      setResult(null);
      setError(err instanceof ApiError ? err.message : t("shop.face.failed"));
    } finally {
      setIsLoading(false);
    }
  }

  function clearError() {
    setError(null);
  }

  return { result, isLoading, error, analyze, clearError };
}
