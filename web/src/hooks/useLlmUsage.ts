"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, getLlmUsage } from "@/lib/api";
import { getAccessToken } from "@/lib/auth/session";
import type { LlmUsage } from "@/types/admin-analytics";
import { rangeOfLastDays } from "./useAdminAnalytics";

interface UseLlmUsageResult {
  usage: LlmUsage | null;
  isLoading: boolean;
  error: string | null;
  refetch: () => Promise<void>;
}

// AI chat usage of the last `days` calendar days. Same loading rules as `useAdminAnalytics`: old data
// stays visible while reloading, and only the latest request may update the state.
export function useLlmUsage(days: number): UseLlmUsageResult {
  const t = useTranslations("admin");
  const [usage, setUsage] = useState<LlmUsage | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const latestRequestRef = useRef(0);

  const load = useCallback(async () => {
    latestRequestRef.current += 1;
    const requestId = latestRequestRef.current;
    const isCurrent = () => latestRequestRef.current === requestId;

    const token = getAccessToken();
    if (!token) {
      setUsage(null);
      setIsLoading(false);
      setError(t("common.loginRequired"));
      return;
    }

    setIsLoading(true);
    setError(null);
    try {
      const result = await getLlmUsage(token, rangeOfLastDays(days));
      if (isCurrent()) setUsage(result);
    } catch (err) {
      if (isCurrent()) {
        setUsage(null);
        setError(err instanceof ApiError ? err.message : t("aiUsage.loadFailed"));
      }
    } finally {
      if (isCurrent()) setIsLoading(false);
    }
  }, [days, t]);

  useEffect(() => {
    async function runEffect() {
      await load();
    }

    void runEffect();

    return () => {
      latestRequestRef.current += 1;
    };
  }, [load]);

  return { usage, isLoading, error, refetch: load };
}
