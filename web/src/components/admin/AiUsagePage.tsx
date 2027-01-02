"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";
import { DailyBars } from "@/components/admin/charts/DailyBars";
import { useChartFormatters } from "@/components/admin/charts/useChartFormatters";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { useLlmUsage } from "@/hooks/useLlmUsage";
import { useFormatters } from "@/i18n/useFormatters";
import type { LlmUsage } from "@/types/admin-analytics";

const RANGE_OPTIONS = [7, 30, 90];

// Read-only usage of the AI chat (Gemini): cost, calls, tokens and time for the last 7/30/90 days
// (Vietnam calendar days on the server side).
export function AiUsagePage() {
  const t = useTranslations("admin");
  const format = useFormatters();
  const [days, setDays] = useState(30);
  const { usage, isLoading, error, refetch } = useLlmUsage(days);

  return (
    <>
      <header className="admin-header">
        <div className="admin-header__title">{t("aiUsage.title")}</div>
        <div className="admin-header__avatar">AD</div>
      </header>

      <section className="admin-content">
        <div className="admin-toolbar admin-analytics__toolbar">
          <div className="admin-analytics__ranges" role="group" aria-label={t("analytics.range")}>
            {RANGE_OPTIONS.map((option) => (
              <button
                key={option}
                type="button"
                className={`btn btn--outline btn--small${option === days ? " btn--selected" : ""}`}
                aria-pressed={option === days}
                onClick={() => setDays(option)}
              >
                {t("analytics.lastDays", { count: option })}
              </button>
            ))}
          </div>
          <button
            type="button"
            className="btn btn--outline btn--small admin-analytics__refresh"
            onClick={() => void refetch()}
          >
            {t("analytics.refresh")}
          </button>
        </div>

        {isLoading && !usage && <LoadingState label={t("aiUsage.loading")} />}
        {!isLoading && error && <ErrorState message={error} />}

        {usage && (
          <div aria-busy={isLoading}>
            <p className="admin-analytics__range" aria-live="polite">
              {t("analytics.shownRange", {
                from: format.isoDay(usage.from),
                to: format.isoDay(usage.to),
              })}
              {isLoading && (
                <span className="admin-analytics__reloading"> · {t("analytics.reloading")}</span>
              )}
            </p>
            <UsageReport usage={usage} />
          </div>
        )}
      </section>
    </>
  );
}

function UsageReport({ usage }: { usage: LlmUsage }) {
  const t = useTranslations("admin");
  const format = useFormatters();
  const chartFormat = useChartFormatters();
  const { totals } = usage;

  // Unknown is not free, so it is never shown as $0.
  const cost = (value: number | null) =>
    value === null ? t("aiUsage.costUnknown") : format.usd(value);
  const seconds = (ms: number | null) =>
    ms === null
      ? "—"
      : t("aiUsage.seconds", { value: format.number(ms / 1000, { maximumFractionDigits: 1 }) });

  const stats = [
    { label: t("aiUsage.totalCost"), value: cost(totals.costUsd) },
    { label: t("aiUsage.calls"), value: format.number(totals.calls) },
    { label: t("aiUsage.failedCalls"), value: format.number(totals.failedCalls) },
    {
      label: t("aiUsage.avgTokens"),
      value:
        totals.avgTokensPerCall === null
          ? "—"
          : format.number(totals.avgTokensPerCall, { maximumFractionDigits: 0 }),
    },
    { label: t("aiUsage.cachedShare"), value: chartFormat.percent(totals.cachedShare) },
    { label: t("aiUsage.p95"), value: seconds(totals.p95LatencyMs) },
  ];
  const daysWithCalls = usage.days.filter((day) => day.calls > 0).reverse();

  return (
    <>
      <div className="admin-stats">
        {stats.map((stat) => (
          <div key={stat.label} className="admin-stat-card">
            <div className="admin-stat-card__label">{stat.label}</div>
            <div className="admin-stat-card__value">{stat.value}</div>
          </div>
        ))}
      </div>

      {totals.callsWithoutCost > 0 && (
        <p className="admin-analytics__note">
          {t("aiUsage.withoutCost", {
            count: totals.callsWithoutCost,
            value: format.number(totals.callsWithoutCost),
          })}
        </p>
      )}

      <div className="admin-analytics__section">
        <h2 className="admin-analytics__title">{t("aiUsage.costPerDay")}</h2>
        {totals.calls === 0 && <div className="admin-table__empty">{t("charts.noData")}</div>}
        {totals.calls > 0 && totals.costUsd === null && (
          <div className="admin-table__empty">{t("aiUsage.costUnknown")}</div>
        )}
        {totals.calls > 0 && totals.costUsd !== null && (
          <DailyBars
            label={t("aiUsage.chartLabel", {
              from: format.isoDay(usage.from),
              to: format.isoDay(usage.to),
              total: format.usd(totals.costUsd),
            })}
            formatValue={format.usd}
            bars={usage.days.map((day) => ({
              date: day.date,
              value: day.costUsd ?? 0,
              tooltip: [
                format.isoDay(day.date),
                t("charts.tooltipRow", { label: t("aiUsage.cost"), value: cost(day.costUsd) }),
                t("charts.tooltipRow", {
                  label: t("aiUsage.calls"),
                  value: format.number(day.calls),
                }),
              ],
            }))}
          />
        )}
      </div>

      <div className="admin-analytics__section">
        <h2 className="admin-analytics__title">{t("aiUsage.perDay")}</h2>
        <p className="admin-analytics__note">{t("aiUsage.perDayNote")}</p>
        <div className="admin-chart__scroll">
          <div className="admin-table admin-table--ai-usage">
            <div className="admin-table__row admin-table__row--ai-usage admin-table__row--head">
              <span>{t("aiUsage.day")}</span>
              <span>{t("aiUsage.calls")}</span>
              <span>{t("aiUsage.failedCalls")}</span>
              <span>{t("aiUsage.inputTokens")}</span>
              <span>{t("aiUsage.cachedTokens")}</span>
              <span>{t("aiUsage.outputTokens")}</span>
              <span>{t("aiUsage.cost")}</span>
              <span>{t("aiUsage.p95")}</span>
            </div>
            {daysWithCalls.map((day) => (
              <div
                key={day.date}
                className="admin-table__row admin-table__row--ai-usage admin-table__row--body"
              >
                <span>{format.isoDay(day.date)}</span>
                <span>{format.number(day.calls)}</span>
                <span>{format.number(day.failedCalls)}</span>
                <span>{format.number(day.promptTokens)}</span>
                <span>{format.number(day.cachedTokens)}</span>
                <span>{format.number(day.thinkingTokens + day.outputTokens)}</span>
                <span>{cost(day.costUsd)}</span>
                <span>{seconds(day.p95LatencyMs)}</span>
              </div>
            ))}
            {daysWithCalls.length === 0 && (
              <div className="admin-table__empty">{t("charts.noData")}</div>
            )}
          </div>
        </div>
      </div>
    </>
  );
}
