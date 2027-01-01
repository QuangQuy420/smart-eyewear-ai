import { screen } from "@testing-library/react";
import { renderWithIntl } from "@/test/intl";
import type { FunnelStep } from "@/types/admin-analytics";
import { FunnelChart } from "./FunnelChart";

const steps: FunnelStep[] = [
  { eventType: "VIEW", users: 1200, conversionFromPrevious: null },
  { eventType: "TRY_ON", users: 1, conversionFromPrevious: 0.4567 },
];

it("describes each step in English, with the singular form for one user", () => {
  renderWithIntl(<FunnelChart steps={steps} />);

  expect(screen.getByTitle("View: 1,200 users · — of previous step")).toBeInTheDocument();
  expect(screen.getByTitle("Try on: 1 user · 45.7% of previous step")).toBeInTheDocument();
});

it("describes each step in Vietnamese", () => {
  renderWithIntl(<FunnelChart steps={steps} />, { locale: "vi" });

  expect(screen.getByTitle("Xem: 1.200 người dùng · — so với bước trước")).toBeInTheDocument();
  expect(screen.getByText("45,7% so với bước trước")).toBeInTheDocument();
});

it("says when there is no data", () => {
  renderWithIntl(<FunnelChart steps={[]} />);
  expect(screen.getByText("No data in this period.")).toBeInTheDocument();
});
