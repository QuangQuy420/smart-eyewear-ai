import { useTranslations } from "next-intl";
import { useLabels } from "@/i18n/useLabels";
import type { FaceShapeCount } from "@/types/admin-analytics";
import { shareOf } from "./chart-utils";
import { useChartFormatters } from "./useChartFormatters";

interface DistributionBarsProps {
  items: FaceShapeCount[];
  total: number;
}

// The 6 face shapes in the order the API returns them, each with its count and share of all analyses in the range. Bar widths are
// relative to the largest shape so small differences stay visible.
export function DistributionBars({ items, total }: DistributionBarsProps) {
  const t = useTranslations("admin");
  const labels = useLabels();
  const chartFormat = useChartFormatters();
  const maxCount = items.reduce((max, item) => Math.max(max, item.count), 0);
  if (items.length === 0 || total === 0 || maxCount === 0) {
    return <div className="admin-table__empty">{t("charts.noData")}</div>;
  }

  return (
    <div className="admin-chart">
      <ul className="admin-chart__rows" aria-label={t("charts.distributionLabel")}>
        {items.map((item) => {
          const label = labels.faceShape(item.faceShape);
          const share = chartFormat.percent(shareOf(item.count, total));
          return (
            <li
              key={item.faceShape}
              className="admin-chart__row"
              title={t("charts.distributionTooltip", {
                label,
                count: item.count,
                value: chartFormat.count(item.count),
                share,
              })}
            >
              <span className="admin-chart__row-label">{label}</span>
              <span className="admin-chart__track">
                <span
                  className="admin-chart__fill"
                  style={{ width: `${shareOf(item.count, maxCount) * 100}%` }}
                />
              </span>
              <span className="admin-chart__row-value">
                <span className="admin-chart__row-count">{chartFormat.count(item.count)}</span>
                <span className="admin-chart__row-note">{share}</span>
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
