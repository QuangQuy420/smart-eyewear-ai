import { fireEvent, screen, waitFor } from "@testing-library/react";
import { ApiError, getLlmUsage } from "@/lib/api";
import { renderWithIntl } from "@/test/intl";
import type { LlmUsage, LlmUsageStats } from "@/types/admin-analytics";
import { AiUsagePage } from "./AiUsagePage";

jest.mock("@/lib/api", () => ({
  getLlmUsage: jest.fn(),
  ApiError: jest.requireActual("@/lib/api/client").ApiError,
}));
jest.mock("@/lib/auth/session", () => ({ getAccessToken: () => "token-123" }));

const mockedUsage = getLlmUsage as jest.Mock;

const none: LlmUsageStats = {
  calls: 0,
  failedCalls: 0,
  promptTokens: 0,
  cachedTokens: 0,
  thinkingTokens: 0,
  outputTokens: 0,
  avgTokensPerCall: null,
  cachedShare: null,
  costUsd: 0,
  callsWithoutCost: 0,
  p95LatencyMs: null,
};
const some: LlmUsageStats = {
  calls: 4,
  failedCalls: 1,
  promptTokens: 12000,
  cachedTokens: 3000,
  thinkingTokens: 150,
  outputTokens: 450,
  avgTokensPerCall: 4200,
  cachedShare: 0.25,
  costUsd: 0.00117,
  callsWithoutCost: 1,
  p95LatencyMs: 2140,
};

function usageOf(stats: LlmUsageStats): LlmUsage {
  return {
    from: "2026-09-28",
    to: "2026-09-29",
    totals: stats,
    days: [
      { date: "2026-09-28", ...none },
      { date: "2026-09-29", ...stats },
    ],
  };
}

const cardValue = (label: string) =>
  screen.getByText(label, { selector: ".admin-stat-card__label" }).nextElementSibling?.textContent;

describe("AiUsagePage", () => {
  afterEach(() => jest.clearAllMocks());

  it("shows the totals, the chart and the days that have calls", async () => {
    mockedUsage.mockResolvedValue(usageOf(some));
    const { container } = renderWithIntl(<AiUsagePage />);

    expect(
      await screen.findByRole("img", {
        name: "Chart of the AI cost per day from Sep 28, 2026 to Sep 29, 2026, $0.0012 in total",
      }),
    ).toBeInTheDocument();
    expect(cardValue("Total cost")).toBe("$0.0012");
    expect(cardValue("Calls")).toBe("4");
    expect(cardValue("Failed calls")).toBe("1");
    expect(cardValue("Average tokens per call")).toBe("4,200");
    expect(cardValue("Input read from cache")).toBe("25.0%");
    expect(cardValue("p95 time")).toBe("2.1 s");
    expect(screen.getByText(/^1 call has no cost/)).toBeInTheDocument();

    const rows = container.querySelectorAll(".admin-table__row--body");
    expect(rows).toHaveLength(1);
    expect(Array.from(rows[0].children).map((cell) => cell.textContent)).toEqual([
      "Sep 29, 2026", "4", "1", "12,000", "3,000", "600", "$0.0012", "2.1 s",
    ]);
  });

  it("says the cost is not known instead of $0 when no price is set", async () => {
    mockedUsage.mockResolvedValue(usageOf({ ...some, costUsd: null, callsWithoutCost: 4 }));
    renderWithIntl(<AiUsagePage />, { locale: "vi" });

    await waitFor(() => expect(cardValue("Tổng chi phí")).toBe("Chưa rõ"));
    expect(screen.getByText(/^4 lượt gọi chưa có chi phí/)).toBeInTheDocument();
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });

  it("shows an empty state without calls", async () => {
    mockedUsage.mockResolvedValue(usageOf(none));
    renderWithIntl(<AiUsagePage />);

    expect(await screen.findAllByText("No data in this period.")).toHaveLength(2);
    expect(cardValue("Calls")).toBe("0");
  });

  it("shows the API error, and loads again for another period", async () => {
    mockedUsage.mockRejectedValueOnce(new ApiError("No access", 403));
    mockedUsage.mockResolvedValueOnce(usageOf(some));
    renderWithIntl(<AiUsagePage />);

    expect(await screen.findByText("No access")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "7 days" }));

    await waitFor(() => expect(cardValue("Calls")).toBe("4"));
    expect(screen.queryByText("No access")).not.toBeInTheDocument();
    expect(mockedUsage).toHaveBeenCalledTimes(2);
  });
});
