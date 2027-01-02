import type { DailyEventCount } from "@/types/admin-analytics";
import {
  createChartFormatters,
  eventTypeColorVar,
  maxDayTotal,
  niceDecimalTicks,
  niceTicks,
  seriesTotals,
  shareOf,
  stackSegments,
} from "./chart-utils";

const day1: DailyEventCount = {
  date: "2026-09-28",
  counts: { VIEW: 10, TRY_ON: 0, LIKE: 3, ADD_TO_CART: 2, PURCHASE: 1 },
};
const day2: DailyEventCount = {
  date: "2026-09-29",
  counts: { VIEW: 20, TRY_ON: 5, LIKE: 0, ADD_TO_CART: 0, PURCHASE: 0 },
};

describe("chart-utils", () => {
  it("stacks a day's non-zero counts bottom → top in funnel order", () => {
    expect(stackSegments(day1)).toEqual([
      { eventType: "VIEW", start: 0, value: 10 },
      { eventType: "LIKE", start: 10, value: 3 },
      { eventType: "ADD_TO_CART", start: 13, value: 2 },
      { eventType: "PURCHASE", start: 15, value: 1 },
    ]);
  });

  it("computes per-series totals and the highest stacked day total", () => {
    expect(seriesTotals([day1, day2])).toEqual({
      VIEW: 30,
      TRY_ON: 5,
      LIKE: 3,
      ADD_TO_CART: 2,
      PURCHASE: 1,
    });
    expect(maxDayTotal([day1, day2])).toBe(25);
    expect(maxDayTotal([])).toBe(0);
  });

  it("returns integer ticks on a nice step, only as many as needed to cover max", () => {
    expect(niceTicks(25)).toEqual([0, 10, 20, 30]);
    expect(niceTicks(41)).toEqual([0, 20, 40, 60]);
    expect(niceTicks(3)).toEqual([0, 1, 2, 3]);
    expect(niceTicks(1)).toEqual([0, 1]);
    expect(niceTicks(0)).toEqual([0, 1]);
  });

  it("returns ticks below 1 for small amounts, without float noise", () => {
    expect(niceDecimalTicks(0.02)).toEqual([0, 0.005, 0.01, 0.015, 0.02]);
    expect(niceDecimalTicks(0.0004)).toEqual([0, 0.0001, 0.0002, 0.0003, 0.0004]);
    expect(niceDecimalTicks(0.3)).toEqual([0, 0.1, 0.2, 0.3]);
    expect(niceDecimalTicks(25)).toEqual([0, 10, 20, 30]);
    expect(niceDecimalTicks(0)).toEqual([0, 1]);
  });

  it("gives each event type its own series color", () => {
    expect(eventTypeColorVar("VIEW")).toBe("var(--admin-chart-1)");
    expect(eventTypeColorVar("PURCHASE")).toBe("var(--admin-chart-5)");
  });

  it("formats numbers and days for the language", () => {
    const en = createChartFormatters("en");
    expect(en.count(12345)).toBe("12,345");
    expect(en.percent(0.4567)).toBe("45.7%");
    expect(en.metric(0.8734)).toBe("0.873");
    expect(en.shortDay("2026-09-29")).toBe("Sep 29");

    const vi = createChartFormatters("vi");
    expect(vi.count(12345)).toBe("12.345");
    expect(vi.percent(0.4567)).toBe("45,7%");
    expect(vi.metric(0.8734)).toBe("0,873");
    expect(vi.shortDay("2026-09-29")).toBe("29/09");
  });

  it("shows a dash for a missing ratio or metric", () => {
    const { percent, metric } = createChartFormatters("en");
    expect(percent(null)).toBe("—");
    expect(metric(null)).toBe("—");
  });

  it("returns the share of a part, 0 when the total is 0", () => {
    expect(shareOf(25, 100)).toBe(0.25);
    expect(shareOf(0, 0)).toBe(0);
  });
});
