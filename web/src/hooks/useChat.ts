"use client";

import { useEffect, useRef, useState } from "react";
import { useLocalizedState } from "@/i18n/useLocalizedState";
import { useStableTranslator, type StableTranslator } from "@/i18n/useStableTranslator";
import { ApiError, sendChat } from "@/lib/api";
import type { ChatMessage, ChatProduct } from "@/types/chat";

// One bubble in the chat panel. Assistant replies also keep the products they suggested, so the
// cards survive in-tab navigation/reloads together with the text.
export interface ChatEntry extends ChatMessage {
  products?: ChatProduct[];
}

interface UseChatResult {
  messages: ChatEntry[];
  isSending: boolean;
  error: string | null;
  send: (text: string) => Promise<void>;
  reset: () => void;
}

// Kept per browser tab (sessionStorage), never in a database.
const STORAGE_KEY = "smart-eyewear:chat:v1";
// Server limits: at most 20 messages per call, each at most 1000 chars.
const MAX_HISTORY = 20;
export const CHAT_MAX_LENGTH = 1000;

function readStoredMessages(): ChatEntry[] {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    // Drop corrupt entries — the server rejects (400) a history with a bad role or empty content.
    return parsed.filter(
      (entry): entry is ChatEntry =>
        typeof entry === "object" &&
        entry !== null &&
        (entry.role === "user" || entry.role === "assistant") &&
        typeof entry.content === "string" &&
        entry.content.trim().length > 0,
    );
  } catch {
    // sessionStorage can be unavailable (privacy mode, blocked storage) or hold bad JSON.
    return [];
  }
}

function writeStoredMessages(messages: ChatEntry[]): void {
  try {
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify(messages));
  } catch {
    // Storage full/blocked — the chat still works, it just won't survive a reload.
  }
}

// Own text for rate limit, AI unavailable and network failure; anything else shows the server's
// message.
function toChatErrorMessage(error: unknown, t: StableTranslator): string {
  if (error instanceof ApiError) {
    if (error.status === 429) return t("shop.chat.tooFast");
    if (error.status === 503) return t("shop.chat.unavailable");
    if (error.status === 0) return t("shop.chat.offline");
    if (error.message) return error.message;
  }
  return t("shop.chat.failed");
}

export function useChat(): UseChatResult {
  const t = useStableTranslator();
  const [messages, setMessages] = useState<ChatEntry[]>([]);
  const [isSending, setIsSending] = useState(false);
  const [error, setError] = useLocalizedState<string | null>(null);
  // True once the stored history has been read — until then the initial empty state must not be
  // written back, or it would wipe the saved conversation.
  const [hydrated, setHydrated] = useState(false);

  // Request-generation counter (bumped on every send, on reset and on unmount): a reply that
  // arrives after a reset or unmount is dropped instead of being appended.
  const latestRequestId = useRef(0);

  // Read in an effect (not the useState initializer) so the first client render matches the
  // server-rendered markup (no sessionStorage there). Deferred to a microtask so the effect never
  // calls setState synchronously in its own body (react-hooks/set-state-in-effect) — same pattern
  // as useStaticFaceOverlay.ts / useFaceTracking.ts.
  useEffect(() => {
    queueMicrotask(() => {
      setMessages(readStoredMessages());
      setHydrated(true);
    });
    return () => {
      latestRequestId.current += 1;
    };
  }, []);

  useEffect(() => {
    if (hydrated) writeStoredMessages(messages);
  }, [hydrated, messages]);

  async function send(text: string) {
    const content = text.trim().slice(0, CHAT_MAX_LENGTH);
    if (!content || isSending) return;

    const requestId = ++latestRequestId.current;
    const history: ChatEntry[] = [...messages, { role: "user", content }];
    setMessages(history);
    setError(null);
    setIsSending(true);
    try {
      const reply = await sendChat(
        // The server caps EVERY history message (assistant replies too) at CHAT_MAX_LENGTH, and
        // a reply can be longer — cap the sent copy only; state/UI keep the full text.
        history
          .slice(-MAX_HISTORY)
          .map(({ role, content: body }) => ({ role, content: body.slice(0, CHAT_MAX_LENGTH) })),
      );
      if (requestId !== latestRequestId.current) return;
      setMessages([
        ...history,
        { role: "assistant", content: reply.reply, products: reply.products ?? [] },
      ]);
    } catch (err) {
      if (requestId !== latestRequestId.current) return;
      setError(toChatErrorMessage(err, t));
    } finally {
      // A superseded request (after reset) must not clear the flag of a newer one; reset()
      // already cleared it for this one.
      if (requestId === latestRequestId.current) setIsSending(false);
    }
  }

  function reset() {
    latestRequestId.current += 1;
    setMessages([]);
    setError(null);
    setIsSending(false);
  }

  return { messages, isSending, error, send, reset };
}
