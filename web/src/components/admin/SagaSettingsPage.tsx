"use client";

import { useTranslations } from "next-intl";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { ApiError, getSagaSettings, updateSagaSettings } from "@/lib/api";
import { useFormatters } from "@/i18n/useFormatters";
import { useLocalizedState } from "@/i18n/useLocalizedState";
import { getAccessToken } from "@/lib/auth/session";

// Mirror the bounds of order-service.
const MIN_INTERVAL_MS = 10000;
const MIN_STUCK_THRESHOLD_MINUTES = 1;
const MIN_ATTEMPTS = 1;
const MAX_ATTEMPTS = 20;

interface FormState {
  intervalMs: string;
  stuckThresholdMinutes: string;
  maxAttempts: string;
}

function blankForm(): FormState {
  return { intervalMs: "", stuckThresholdMinutes: "", maxAttempts: "" };
}

// View and edit the live retry settings of the checkout saga reconciliation job (retry interval,
// stuck threshold, max attempts).
export function SagaSettingsPage() {
  const t = useTranslations("admin");
  const format = useFormatters();
  const [form, setForm] = useState<FormState>(blankForm());
  const [updatedAt, setUpdatedAt] = useState<string | null>(null);

  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useLocalizedState<string | null>(null);
  const [isSaved, setIsSaved] = useState(false);
  // A language change loads again (to translate a load error) but must not undo unsaved edits.
  const hasLoadedRef = useRef(false);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      const token = getAccessToken();
      if (!token) {
        if (!cancelled) {
          setLoadError(t("common.loginRequired"));
          setIsLoading(false);
        }
        return;
      }

      setLoadError(null);
      try {
        const settings = await getSagaSettings(token);
        if (cancelled || hasLoadedRef.current) return;
        hasLoadedRef.current = true;
        setForm({
          intervalMs: String(settings.intervalMs),
          stuckThresholdMinutes: String(settings.stuckThresholdMinutes),
          maxAttempts: String(settings.maxAttempts),
        });
        setUpdatedAt(settings.updatedAt);
      } catch (err) {
        if (!cancelled) {
          setLoadError(err instanceof ApiError ? err.message : t("settings.loadFailed"));
        }
      } finally {
        if (!cancelled) setIsLoading(false);
      }
    }

    void load();
    return () => {
      cancelled = true;
    };
  }, [t]);

  function updateField<K extends keyof FormState>(key: K, value: FormState[K]) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setIsSaved(false);

    const intervalMs = Number(form.intervalMs);
    const stuckThresholdMinutes = Number(form.stuckThresholdMinutes);
    const maxAttempts = Number(form.maxAttempts);

    if (!Number.isInteger(intervalMs) || intervalMs < MIN_INTERVAL_MS) {
      setError(t("settings.intervalInvalid", { min: MIN_INTERVAL_MS }));
      return;
    }
    if (
      !Number.isInteger(stuckThresholdMinutes) ||
      stuckThresholdMinutes < MIN_STUCK_THRESHOLD_MINUTES
    ) {
      setError(t("settings.stuckThresholdInvalid", { min: MIN_STUCK_THRESHOLD_MINUTES }));
      return;
    }
    if (
      !Number.isInteger(maxAttempts) ||
      maxAttempts < MIN_ATTEMPTS ||
      maxAttempts > MAX_ATTEMPTS
    ) {
      setError(t("settings.maxAttemptsInvalid", { min: MIN_ATTEMPTS, max: MAX_ATTEMPTS }));
      return;
    }

    const token = getAccessToken();
    if (!token) {
      setError(t("common.loginRequired"));
      return;
    }

    setIsSubmitting(true);
    try {
      const updated = await updateSagaSettings(token, {
        intervalMs,
        stuckThresholdMinutes,
        maxAttempts,
      });
      setForm({
        intervalMs: String(updated.intervalMs),
        stuckThresholdMinutes: String(updated.stuckThresholdMinutes),
        maxAttempts: String(updated.maxAttempts),
      });
      setUpdatedAt(updated.updatedAt);
      setIsSaved(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("settings.saveFailed"));
    } finally {
      setIsSubmitting(false);
    }
  }

  if (isLoading) return <LoadingState label={t("settings.loading")} />;
  if (loadError) return <ErrorState message={loadError} />;

  return (
    <>
      <header className="admin-form-header">
        <div className="admin-form-header__actions">
          <button
            type="submit"
            form="saga-settings-form"
            className="btn btn--primary"
            disabled={isSubmitting}
          >
            {isSubmitting ? t("settings.saving") : t("settings.save")}
          </button>
        </div>
      </header>

      <form id="saga-settings-form" className="admin-form" onSubmit={handleSubmit}>
        <div className="admin-form__title">{t("settings.title")}</div>
        <div className="admin-form__subtitle">{t("settings.subtitle")}</div>

        {error && <p className="field-error">{error}</p>}
        {isSaved && <p role="status">{t("settings.saved")}</p>}

        <div className="admin-form-card">
          <div className="admin-form-card__title">{t("settings.parameters")}</div>

          <label className="admin-form-field" htmlFor="settings-interval-ms">
            {t("settings.interval")}
          </label>
          <input
            id="settings-interval-ms"
            type="number"
            min={MIN_INTERVAL_MS}
            step={1000}
            className="admin-form-input"
            value={form.intervalMs}
            onChange={(event) => updateField("intervalMs", event.target.value)}
          />

          <label className="admin-form-field" htmlFor="settings-stuck-threshold">
            {t("settings.stuckThreshold")}
          </label>
          <input
            id="settings-stuck-threshold"
            type="number"
            min={MIN_STUCK_THRESHOLD_MINUTES}
            step={1}
            className="admin-form-input"
            value={form.stuckThresholdMinutes}
            onChange={(event) => updateField("stuckThresholdMinutes", event.target.value)}
          />

          <label className="admin-form-field" htmlFor="settings-max-attempts">
            {t("settings.maxAttempts")}
          </label>
          <input
            id="settings-max-attempts"
            type="number"
            min={MIN_ATTEMPTS}
            max={MAX_ATTEMPTS}
            step={1}
            className="admin-form-input"
            value={form.maxAttempts}
            onChange={(event) => updateField("maxAttempts", event.target.value)}
          />
        </div>

        {updatedAt && (
          <p className="admin-table__tag">
            {t("settings.updatedAt", { date: format.dateTime(updatedAt) })}
          </p>
        )}
      </form>
    </>
  );
}
