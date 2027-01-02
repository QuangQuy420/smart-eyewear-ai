import { niceDecimalTicks } from "./chart-utils";
import { useChartFormatters } from "./useChartFormatters";

export interface DailyBar {
  date: string; // YYYY-MM-DD
  value: number;
  // Lines of the hover text.
  tooltip: string[];
}

interface DailyBarsProps {
  bars: DailyBar[];
  // What the chart shows, for screen readers.
  label: string;
  formatValue: (value: number) => string;
}

// Same drawing space as BarChart, with a wider left margin for labels such as "$0.0005".
const WIDTH = 720;
const HEIGHT = 260;
const MARGIN = { top: 12, right: 8, bottom: 28, left: 72 };
const PLOT_WIDTH = WIDTH - MARGIN.left - MARGIN.right;
const PLOT_HEIGHT = HEIGHT - MARGIN.top - MARGIN.bottom;
const MAX_X_LABELS = 8;
const MAX_BAR_WIDTH = 48;

// One plain bar per day for a single measure that can be far below 1. One series, so no legend: the
// title above the chart names it. Hovering a day shows its `tooltip`.
export function DailyBars({ bars, label, formatValue }: DailyBarsProps) {
  const chartFormat = useChartFormatters();
  if (bars.length === 0) return null;

  const ticks = niceDecimalTicks(Math.max(...bars.map((bar) => bar.value)));
  const axisTop = ticks[ticks.length - 1];
  const slotWidth = PLOT_WIDTH / bars.length;
  const barWidth = Math.max(1, Math.min(slotWidth * 0.72, MAX_BAR_WIDTH));
  const labelEvery = Math.ceil(bars.length / MAX_X_LABELS);
  const yOf = (value: number) => MARGIN.top + PLOT_HEIGHT - (value / axisTop) * PLOT_HEIGHT;

  return (
    <div className="admin-chart">
      <div className="admin-chart__scroll">
        <svg
          className="admin-chart__svg"
          viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
          role="img"
          aria-label={label}
        >
          {ticks.map((tick) => (
            <g key={tick}>
              <line
                className="admin-chart__grid"
                x1={MARGIN.left}
                x2={WIDTH - MARGIN.right}
                y1={yOf(tick)}
                y2={yOf(tick)}
              />
              <text
                className="admin-chart__axis-label"
                x={MARGIN.left - 6}
                y={yOf(tick)}
                textAnchor="end"
                dominantBaseline="middle"
              >
                {formatValue(tick)}
              </text>
            </g>
          ))}

          {bars.map((bar, index) => {
            const slotX = MARGIN.left + index * slotWidth;
            return (
              <g key={bar.date}>
                {/* Full-height hit area, so a short bar is still easy to hover. */}
                <rect
                  className="admin-chart__hit"
                  x={slotX}
                  y={MARGIN.top}
                  width={slotWidth}
                  height={PLOT_HEIGHT}
                >
                  <title>{bar.tooltip.join("\n")}</title>
                </rect>
                {bar.value > 0 && (
                  <rect
                    className="admin-chart__segment"
                    x={slotX + (slotWidth - barWidth) / 2}
                    y={yOf(bar.value)}
                    width={barWidth}
                    height={yOf(0) - yOf(bar.value)}
                    fill="var(--admin-chart-1)"
                  />
                )}
                {index % labelEvery === 0 && (
                  <text
                    className="admin-chart__axis-label"
                    x={slotX + slotWidth / 2}
                    y={HEIGHT - MARGIN.bottom + 16}
                    textAnchor="middle"
                  >
                    {chartFormat.shortDay(bar.date)}
                  </text>
                )}
              </g>
            );
          })}

          <line
            className="admin-chart__baseline"
            x1={MARGIN.left}
            x2={WIDTH - MARGIN.right}
            y1={yOf(0)}
            y2={yOf(0)}
          />
        </svg>
      </div>
    </div>
  );
}
