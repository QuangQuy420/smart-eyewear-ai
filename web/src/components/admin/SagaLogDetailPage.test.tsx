import { render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { getOrderSagaLogs } from "@/lib/api";
import type { Locale } from "@/i18n/config";
import { MESSAGES } from "@/i18n/messages";
import type { OrderSagaLog } from "@/types/saga-log";
import { SagaLogDetailPage } from "./SagaLogDetailPage";

jest.mock("@/lib/api", () => ({
  getOrderSagaLogs: jest.fn(),
  ApiError: jest.requireActual("@/lib/api/client").ApiError,
}));
jest.mock("@/lib/auth/session", () => ({ getAccessToken: () => "token-123" }));
jest.mock("@/hooks/usePageParam", () => ({ usePageParam: () => [1, jest.fn()] }));

const mockedGetLogs = getOrderSagaLogs as jest.Mock;

const log: OrderSagaLog = {
  stage: "PAYMENT_FAILED",
  level: "WARN",
  message: "",
  sourceService: "PAYMENT_SERVICE",
  targetService: null,
  errorDetail: "The card was declined.",
  retryCount: null,
  occurredAt: "2026-09-29T03:00:00Z",
};

function pageOf(errorDetail: string) {
  return { data: [{ ...log, errorDetail }], meta: { page: 1, limit: 20, total: 1, totalPages: 1 } };
}

// Same provider element for both languages, so changing `locale` updates the page in place.
function page(locale: Locale) {
  return (
    <NextIntlClientProvider locale={locale} messages={MESSAGES[locale]} timeZone="Asia/Ho_Chi_Minh">
      <SagaLogDetailPage orderId="order-1" date="2026-09-29" />
    </NextIntlClientProvider>
  );
}

it("translates the labels and loads the log again when the language changes", async () => {
  mockedGetLogs.mockResolvedValue(pageOf("The card was declined."));
  const { rerender } = render(page("en"));

  expect(await screen.findByText("Payment failed")).toBeInTheDocument();
  expect(screen.getByText("Sent by")).toBeInTheDocument();
  expect(screen.getByText("Failed")).toBeInTheDocument();
  expect(screen.getByText("The card was declined.")).toBeInTheDocument();
  expect(mockedGetLogs).toHaveBeenCalledTimes(1);

  mockedGetLogs.mockResolvedValue(pageOf("Thẻ bị từ chối."));
  rerender(page("vi"));

  expect(await screen.findByText("Thẻ bị từ chối.")).toBeInTheDocument();
  expect(screen.getByText("Nơi bắn sự kiện")).toBeInTheDocument();
  expect(screen.getByText("Thất bại")).toBeInTheDocument();
  expect(mockedGetLogs).toHaveBeenCalledTimes(2);
});
