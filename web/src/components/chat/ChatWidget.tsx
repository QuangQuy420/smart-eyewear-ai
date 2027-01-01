"use client";

import { useTranslations } from "next-intl";
import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { CHAT_MAX_LENGTH, useChat } from "@/hooks/useChat";
import { ChatProductCard } from "./ChatProductCard";

const QUICK_PROMPTS = ["roundFace", "menBudget", "womenOffice"] as const;

// Panel width breakpoint where the open panel covers the whole screen (matches globals.css).
const FULL_SCREEN_QUERY = "(max-width: 640px)";

// Floating chat button (bottom-right of every shop page) + AI consultant panel. Mounted once
// in the (shop) layout, so the conversation also stays in memory across in-tab navigation; the
// history itself lives in sessionStorage via useChat.
export function ChatWidget() {
  const t = useTranslations("shop.chat");
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState("");
  const { messages, isSending, error, send, reset } = useChat();
  const listRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  // Esc closes the panel while it is open.
  useEffect(() => {
    if (!open) return;
    function handleKeyDown(event: globalThis.KeyboardEvent) {
      if (event.key === "Escape") setOpen(false);
    }
    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [open]);

  useEffect(() => {
    if (open) inputRef.current?.focus();
  }, [open]);

  // Keep the newest message / typing indicator in view.
  useEffect(() => {
    const list = listRef.current;
    if (open && list) list.scrollTop = list.scrollHeight;
  }, [open, messages, isSending, error]);

  function submit(text: string) {
    if (!text.trim() || isSending) return;
    setDraft("");
    void send(text);
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    submit(draft);
  }

  // Enter sends, Shift+Enter adds a new line; ignored while an IME (Vietnamese Telex) is composing.
  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submit(draft);
    }
  }

  // On phones the panel covers the page, so close it when the user opens a suggested product.
  function handleProductSelect() {
    if (window.matchMedia(FULL_SCREEN_QUERY).matches) setOpen(false);
  }

  return (
    <div className="chat-widget">
      {open && (
        <div
          id="chat-panel"
          className="chat-panel"
          role="dialog"
          aria-labelledby="chat-panel-title"
        >
          <div className="chat-panel__header">
            <span className="chat-panel__avatar" aria-hidden="true">
              <ChatIcon />
            </span>
            <div className="chat-panel__heading">
              <h2 id="chat-panel-title" className="chat-panel__title">
                {t("title")}
              </h2>
              <p className="chat-panel__subtitle">{t("subtitle")}</p>
            </div>
            <button
              type="button"
              className="chat-panel__icon-button"
              onClick={reset}
              disabled={messages.length === 0 && !error}
              aria-label={t("startNewChat")}
              title={t("newChat")}
            >
              <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M3 12a9 9 0 1 0 3-6.7" />
                <path d="M3 4v5h5" />
              </svg>
            </button>
            <button
              type="button"
              className="chat-panel__icon-button"
              onClick={() => setOpen(false)}
              aria-label={t("close")}
              title={t("close")}
            >
              <CloseIcon />
            </button>
          </div>

          <div className="chat-panel__messages" ref={listRef} aria-live="polite">
            <div className="chat-message chat-message--assistant">
              <p className="chat-message__bubble">{t("greeting")}</p>
            </div>

            {messages.length === 0 && (
              <div className="chat-panel__prompts">
                {QUICK_PROMPTS.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    className="chat-panel__prompt"
                    onClick={() => submit(t(`prompts.${prompt}`))}
                    disabled={isSending}
                  >
                    {t(`prompts.${prompt}`)}
                  </button>
                ))}
              </div>
            )}

            {messages.map((message, index) => (
              <div
                // History is append-only (or cleared whole), so the index is a stable key.
                key={index}
                className={`chat-message chat-message--${message.role}`}
              >
                {/* Plain text only — never render the AI reply as HTML. */}
                <p className="chat-message__bubble">{message.content}</p>
                {message.products && message.products.length > 0 && (
                  <div className="chat-message__products">
                    {message.products.map((product) => (
                      <ChatProductCard
                        key={product.id}
                        product={product}
                        onSelect={handleProductSelect}
                      />
                    ))}
                  </div>
                )}
              </div>
            ))}

            {isSending && (
              <div className="chat-message chat-message--assistant" role="status">
                <span className="chat-typing">
                  <span className="chat-typing__dot" />
                  <span className="chat-typing__dot" />
                  <span className="chat-typing__dot" />
                  <span className="chat-typing__label">{t("typing")}</span>
                </span>
              </div>
            )}

            {error && (
              <p className="chat-panel__error" role="alert">
                {error}
              </p>
            )}
          </div>

          <form className="chat-panel__form" onSubmit={handleSubmit}>
            <textarea
              ref={inputRef}
              className="chat-panel__input"
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={handleKeyDown}
              maxLength={CHAT_MAX_LENGTH}
              rows={1}
              placeholder={t("placeholder")}
              aria-label={t("inputLabel")}
            />
            <button
              type="submit"
              className="chat-panel__send"
              disabled={isSending || !draft.trim()}
              aria-label={t("send")}
            >
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M22 2 11 13" />
                <path d="M22 2 15 22l-4-9-9-4 20-7z" />
              </svg>
            </button>
          </form>
          <p className="chat-panel__note">{t("note")}</p>
        </div>
      )}

      <button
        type="button"
        className={`chat-fab${open ? " chat-fab--open" : ""}`}
        onClick={() => setOpen((current) => !current)}
        aria-expanded={open}
        aria-controls="chat-panel"
        aria-label={t(open ? "closeAssistant" : "open")}
      >
        {open ? <CloseIcon /> : <ChatIcon />}
      </button>
    </div>
  );
}

function ChatIcon() {
  return (
    <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z" />
      <path d="M8.5 11h.01M12 11h.01M15.5 11h.01" />
    </svg>
  );
}

function CloseIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
      <path d="M18 6 6 18M6 6l12 12" />
    </svg>
  );
}
