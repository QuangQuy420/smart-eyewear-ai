// Pure helpers for the admin analytics charts. No React, no I/O.

import { INTL_TAGS, type Locale } from "@/i18n/config";
import type { DailyEventCount, FunnelEventType } from "@/types/admin-analytics";

// Funnel order — also the stacking order (bottom → top) and the series color order
// (--admin-chart-1..5) of the daily bar chart.
export const FUNNEL_EVENT_TYPES: FunnelEventType[] = [
  "VIEW",
  "TRY_ON",
  "LIKE",
  "ADD_TO_CART",
  "PURCHASE",
];

// CSS variable of an event type's series color — fixed per event type, never per rank.
export function eventTypeColorVar(eventType: FunnelEventType): string {
  return `var(--admin-chart-${FUNNEL_EVENT_TYPES.indexOf(eventType) + 1})`;
}

export function dayTotal(day: DailyEventCount): number {
  return FUNNEL_EVENT_TYPES.reduce((sum, type) => sum + (day.counts[type] ?? 0), 0);
}

export interface StackSegment {
  eventType: FunnelEventType;
  start: number; // cumulative count below this segment
  value: number;
}

// Non-zero segments of one day's stacked bar, bottom → top in funnel order.
export function stackSegments(day: DailyEventCount): StackSegment[] {
  const segments: StackSegment[] = [];
  let start = 0;
  for (const eventType of FUNNEL_EVENT_TYPES) {
    const value = day.counts[eventType] ?? 0;
    if (value > 0) {
      segments.push({ eventType, start, value });
      start += value;
    }
  }
  return segments;
}

// Highest stacked total across the days (0 when there is no data).
export function maxDayTotal(days: DailyEventCount[]): number {
  return days.reduce((max, day) => Math.max(max, dayTotal(day)), 0);
}

// Sum of one event type over the whole range (shown in the legend).
export function seriesTotals(days: DailyEventCount[]): Record<FunnelEventType, number> {
  const totals = { VIEW: 0, TRY_ON: 0, LIKE: 0, ADD_TO_CART: 0, PURCHASE: 0 };
  for (const day of days) {
    for (const type of FUNNEL_EVENT_TYPES) {
      totals[type] += day.counts[type] ?? 0;
    }
  }
  return totals;
}

// Integer axis ticks from 0 up to the first multiple of a "nice" step (1, 2, 5 × 10^k, at least
// 1) that covers `max`, aiming for about `targetSteps` steps — only as many ticks as needed, so
// small or awkward maxima do not leave the plot mostly empty. [0, 1] when max is 0.
export function niceTicks(max: number, targetSteps = 4): number[] {
  return ticksUpTo(max, Math.max(1, Math.round(niceStep(max, targetSteps))));
}

// Same, but the step can be below 1 — for amounts such as $0.02.
export function niceDecimalTicks(max: number, targetSteps = 4): number[] {
  return ticksUpTo(max, niceStep(max, targetSteps));
}

function niceStep(max: number, targetSteps: number): number {
  const rawStep = max > 0 ? max / targetSteps : 1;
  const magnitude = 10 ** Math.floor(Math.log10(rawStep));
  const normalized = rawStep / magnitude;
  const niceNormalized = normalized <= 1 ? 1 : normalized <= 2 ? 2 : normalized <= 5 ? 5 : 10;
  return niceNormalized * magnitude;
}

// The tiny tolerance and the rounding hide float noise (0.3 / 0.1 = 2.9999…, 3 * 0.1 = 0.3000…4).
function ticksUpTo(max: number, step: number): number[] {
  const count = Math.max(1, Math.ceil(max / step - 1e-9));
  return Array.from({ length: count + 1 }, (_, index) => Number((index * step).toPrecision(12)));
}

export interface ChartFormatters {
  count: (value: number) => string;
  // 0.4567 → "45.7%"; null → "—". Ratios above 1 are possible (independent funnel steps).
  percent: (ratio: number | null) => string;
  // Model metric in [0, 1] → "0.873"; null → "—".
  metric: (value: number | null | undefined) => string;
  // "2026-09-29" → "Sep 29" ("29/09" in Vietnamese) for compact axis labels.
  shortDay: (isoDate: string) => string;
}

export function createChartFormatters(locale: Locale): ChartFormatters {
  const tag = INTL_TAGS[locale];
  return {
    count: (value) => value.toLocaleString(tag),
    percent: (ratio) =>
      ratio === null || !Number.isFinite(ratio)
        ? "—"
        : ratio.toLocaleString(tag, {
            style: "percent",
            minimumFractionDigits: 1,
            maximumFractionDigits: 1,
          }),
    metric: (value) =>
      value === null || value === undefined || !Number.isFinite(value)
        ? "—"
        : value.toLocaleString(tag, { minimumFractionDigits: 3, maximumFractionDigits: 3 }),
    shortDay: (isoDate) => {
      const day = new Date(`${isoDate}T00:00:00Z`);
      if (Number.isNaN(day.getTime())) return isoDate;
      if (locale === "vi") return `${isoDate.slice(8, 10)}/${isoDate.slice(5, 7)}`;
      return day.toLocaleDateString(tag, { timeZone: "UTC", month: "short", day: "numeric" });
    },
  };
}

// Share of `part` in `total` as a ratio; 0 when total is 0.
export function shareOf(part: number, total: number): number {
  return total > 0 ? part / total : 0;
}
