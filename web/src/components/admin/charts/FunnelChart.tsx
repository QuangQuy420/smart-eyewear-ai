import { useTranslations } from "next-intl";
import type { FunnelStep } from "@/types/admin-analytics";
import { shareOf } from "./chart-utils";
import { useChartFormatters } from "./useChartFormatters";

interface FunnelChartProps {
  steps: FunnelStep[];
}

// View → Try on → Like → Add to cart → Purchase funnel: one horizontal
// bar per step, width relative to the largest step, with the user count and the ratio to the
// previous step ("—" when the API returns null: first step, or previous step had 0 users).
export function FunnelChart({ steps }: FunnelChartProps) {
  const t = useTranslations("admin");
  const chartFormat = useChartFormatters();
  const maxUsers = steps.reduce((max, step) => Math.max(max, step.users), 0);
  if (steps.length === 0 || maxUsers === 0) {
    return <div className="admin-table__empty">{t("charts.noData")}</div>;
  }

  return (
    <div className="admin-chart">
      <ol className="admin-chart__rows" aria-label={t("charts.funnelLabel")}>
        {steps.map((step) => {
          const label = t(`eventType.${step.eventType}`);
          const conversion = chartFormat.percent(step.conversionFromPrevious);
          return (
            <li
              key={step.eventType}
              className="admin-chart__row"
              title={t("charts.funnelTooltip", {
                label,
                count: step.users,
                value: chartFormat.count(step.users),
                conversion,
              })}
            >
              <span className="admin-chart__row-label">{label}</span>
              <span className="admin-chart__track">
                <span
                  className="admin-chart__fill"
                  style={{ width: `${shareOf(step.users, maxUsers) * 100}%` }}
                />
              </span>
              <span className="admin-chart__row-value">
                <span className="admin-chart__row-count">{chartFormat.count(step.users)}</span>
                <span className="admin-chart__row-note">{t("charts.funnelConversion", { conversion })}</span>
              </span>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
