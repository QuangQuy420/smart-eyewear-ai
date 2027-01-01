import { act, render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { useEffect } from "react";
import type { Locale } from "./config";
import { MESSAGES } from "./messages";
import { useLocalizedState } from "./useLocalizedState";

type SetError = (value: string | null) => void;

function Probe({ onRender }: { onRender: (setError: SetError) => void }) {
  const [error, setError] = useLocalizedState<string | null>(null);
  useEffect(() => onRender(setError), [onRender, setError]);
  return <p>{error ?? "none"}</p>;
}

const onRender = jest.fn<void, [SetError]>();
const latestSetError = () => onRender.mock.lastCall![0];

function ui(locale: Locale) {
  return (
    <NextIntlClientProvider locale={locale} messages={MESSAGES[locale]}>
      <Probe onRender={onRender} />
    </NextIntlClientProvider>
  );
}

describe("useLocalizedState", () => {
  it("drops a message when the language changes, and one that arrives late", () => {
    const { rerender } = render(ui("en"));
    const setErrorInEnglish = latestSetError();
    act(() => setErrorInEnglish("Order not found"));
    expect(screen.getByText("Order not found")).toBeInTheDocument();

    rerender(ui("vi"));
    expect(screen.getByText("none")).toBeInTheDocument();

    // The answer to a request sent before the change is still in English.
    act(() => setErrorInEnglish("Order not found"));
    expect(screen.getByText("none")).toBeInTheDocument();

    act(() => latestSetError()("Không tìm thấy đơn hàng"));
    expect(screen.getByText("Không tìm thấy đơn hàng")).toBeInTheDocument();
  });
});
