import { useLocale } from "next-intl";
import { useMemo } from "react";
import { createChartFormatters, type ChartFormatters } from "./chart-utils";

export function useChartFormatters(): ChartFormatters {
  const locale = useLocale();
  return useMemo(() => createChartFormatters(locale), [locale]);
}
