import { act } from "@testing-library/react";
import { ApiError, sendChat } from "@/lib/api";
import { renderHookWithIntl } from "@/test/intl";
import type { ChatProduct } from "@/types/chat";
import { useChat } from "./useChat";

jest.mock("@/lib/api", () => ({
  sendChat: jest.fn(),
  ApiError: jest.requireActual("@/lib/api/client").ApiError,
}));

const mockedSendChat = sendChat as jest.Mock;

// Renders the hook and flushes the microtask that loads the (empty) stored history.
async function renderChat() {
  const rendered = renderHookWithIntl(() => useChat());
  await act(async () => {});
  return rendered;
}

describe("useChat", () => {
  beforeEach(() => {
    sessionStorage.clear();
  });

  afterEach(() => {
    jest.clearAllMocks();
  });

  it("appends the user message and the assistant reply with products on success", async () => {
    const products = [{ id: "p1", name: "Aviator Classic" }] as ChatProduct[];
    mockedSendChat.mockResolvedValue({ reply: "Square frames suit a round face.", products });
    const { result } = await renderChat();

    await act(async () => {
      await result.current.send("  Which glasses suit a round face?  ");
    });

    expect(mockedSendChat).toHaveBeenCalledWith([
      { role: "user", content: "Which glasses suit a round face?" },
    ]);
    expect(result.current.messages).toEqual([
      { role: "user", content: "Which glasses suit a round face?" },
      { role: "assistant", content: "Square frames suit a round face.", products },
    ]);
    expect(result.current.isSending).toBe(false);
    expect(result.current.error).toBeNull();
  });

  it("shows its own message and clears isSending when the AI is unavailable", async () => {
    mockedSendChat.mockRejectedValue(new ApiError("Service Unavailable", 503));
    const { result } = await renderChat();

    await act(async () => {
      await result.current.send("Hello");
    });

    expect(result.current.error).toBe(
      "The assistant is not available right now. Please try again later.",
    );
    expect(result.current.isSending).toBe(false);
    expect(result.current.messages).toEqual([{ role: "user", content: "Hello" }]);
  });
});
