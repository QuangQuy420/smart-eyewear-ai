import { renderHook, waitFor } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { createElement, type ComponentProps, type ReactNode } from "react";
import type { Locale } from "@/i18n/config";
import { MESSAGES } from "@/i18n/messages";
import { ApiError, getForYouRecommendations } from "@/lib/api";
import { renderHookWithIntl } from "@/test/intl";
import { getAccessToken } from "@/lib/auth/session";
import type { RecommendedProduct } from "@/types/recommendation";
import { useForYouRecommendations } from "./useForYouRecommendations";

jest.mock("@/lib/api", () => ({
  getForYouRecommendations: jest.fn(),
  ApiError: jest.requireActual("@/lib/api/client").ApiError,
}));

jest.mock("@/lib/auth/session", () => ({
  getAccessToken: jest.fn(),
}));

const mockedGetForYou = getForYouRecommendations as jest.Mock;
const mockedGetAccessToken = getAccessToken as jest.Mock;

describe("useForYouRecommendations", () => {
  afterEach(() => {
    jest.clearAllMocks();
  });

  it("does not fetch and returns no items when logged out", async () => {
    mockedGetAccessToken.mockReturnValue(null);

    const { result } = renderHookWithIntl(() => useForYouRecommendations(8));

    await waitFor(() => expect(result.current.isLoading).toBe(false));

    expect(mockedGetForYou).not.toHaveBeenCalled();
    expect(result.current.items).toEqual([]);
    expect(result.current.error).toBeNull();
  });

  it("loads the for-you items with the access token when logged in", async () => {
    const items = [{ id: "p1", name: "Aviator Classic" }] as RecommendedProduct[];
    mockedGetAccessToken.mockReturnValue("token-123");
    mockedGetForYou.mockResolvedValue({
      items,
      faceShape: "OVAL",
      faceAnalysisId: "fa-1",
      modelVersion: "v1",
      alpha: 0.6,
      beta: 0.4,
    });

    const { result } = renderHookWithIntl(() => useForYouRecommendations(8));

    await waitFor(() => expect(result.current.isLoading).toBe(false));

    expect(mockedGetForYou).toHaveBeenCalledWith("token-123", 8);
    expect(result.current.items).toEqual(items);
    expect(result.current.error).toBeNull();
  });

  it("loads the items again when the language changes", async () => {
    mockedGetAccessToken.mockReturnValue("token-123");
    mockedGetForYou.mockResolvedValue({ items: [] });
    let locale: Locale = "en";
    const wrapper = ({ children }: { children: ReactNode }) =>
      createElement(
        NextIntlClientProvider,
        { locale, messages: MESSAGES[locale] } as ComponentProps<typeof NextIntlClientProvider>,
        children,
      );
    const { rerender } = renderHook(() => useForYouRecommendations(8), { wrapper });
    await waitFor(() => expect(mockedGetForYou).toHaveBeenCalledTimes(1));

    // router.refresh() renders the same language again: no new request.
    rerender();
    expect(mockedGetForYou).toHaveBeenCalledTimes(1);

    locale = "vi";
    rerender();
    await waitFor(() => expect(mockedGetForYou).toHaveBeenCalledTimes(2));
  });

  it("surfaces an API error message and clears items", async () => {
    mockedGetAccessToken.mockReturnValue("token-123");
    mockedGetForYou.mockRejectedValue(new ApiError("Your session has expired", 401));

    const { result } = renderHookWithIntl(() => useForYouRecommendations(8));

    await waitFor(() => expect(result.current.isLoading).toBe(false));

    expect(result.current.error).toBe("Your session has expired");
    expect(result.current.items).toEqual([]);
  });
});
