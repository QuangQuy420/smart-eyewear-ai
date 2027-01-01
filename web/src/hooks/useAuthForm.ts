"use client";

import { useState } from "react";
import { useLocalizedState } from "@/i18n/useLocalizedState";
import { useStableTranslator } from "@/i18n/useStableTranslator";
import { ApiError } from "@/lib/api";

interface UseAuthFormResult<TPayload, TResponse> {
  isSubmitting: boolean;
  error: string | null;
  success: boolean;
  submit: (payload: TPayload) => Promise<TResponse | null>;
}

export function useAuthForm<TPayload, TResponse>(
    action: (payload: TPayload) => Promise<TResponse>,
): UseAuthFormResult<TPayload, TResponse> {
  const t = useStableTranslator();
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useLocalizedState<string | null>(null);
  const [success, setSuccess] = useState(false);

  async function submit(payload: TPayload): Promise<TResponse | null> {
    setIsSubmitting(true);
    setError(null);
    setSuccess(false);

    try {
      const response = await action(payload);
      setSuccess(true);
      return response;
    } catch (err) {
      setError(
          err instanceof ApiError
              ? err.message
              : t("common.errors.unexpected"),
      );
      return null;
    } finally {
      setIsSubmitting(false);
    }
  }

  return {
    isSubmitting,
    error,
    success,
    submit,
  };
}