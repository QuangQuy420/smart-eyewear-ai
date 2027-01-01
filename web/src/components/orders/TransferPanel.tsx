"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState, type ReactNode } from "react";
import { useFormatters } from "@/i18n/useFormatters";
import { getTransferInfo } from "@/lib/api";
import { getAccessToken } from "@/lib/auth/session";
import type { TransferInfo } from "@/types/order";

const REFRESH_INTERVAL_MS = 5000;

const strong = (chunks: ReactNode) => <strong>{chunks}</strong>;

interface TransferPanelProps {
  orderId: string;
  deadline: string | null;
}

// Shown while a bank-transfer order waits for the money: the QR, the account to pay to, and how
// long the order is kept. OrderDetailPage polls the order and removes this panel once it is paid.
export function TransferPanel({ orderId, deadline }: TransferPanelProps) {
  const t = useTranslations("shop.transfer");
  const format = useFormatters();
  const [info, setInfo] = useState<TransferInfo | null>(null);
  const [qrFailed, setQrFailed] = useState(false);
  const [copied, setCopied] = useState(false);
  const [now, setNow] = useState(() => Date.now());

  // Re-read regularly: the payment is created a moment after the order, and a transfer that is too
  // small lowers the remaining amount (and so the QR).
  useEffect(() => {
    let cancelled = false;
    let timer: number | undefined;

    async function load() {
      const token = getAccessToken();
      if (!token) return;
      try {
        const result = await getTransferInfo(token, orderId);
        if (!cancelled) setInfo(result);
      } catch {
        // Not ready yet or a short outage; the next read tries again.
      }
      if (!cancelled) timer = window.setTimeout(load, REFRESH_INTERVAL_MS);
    }

    void load();
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [orderId]);

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  const secondsLeft =
    deadline === null ? null : Math.max(0, Math.ceil((Date.parse(deadline) - now) / 1000));

  if (secondsLeft === 0) {
    return (
      <section className="order-detail__section" aria-label={t("label")}>
        <h2>{t("expiredTitle")}</h2>
        <p>{t("expiredText")}</p>
      </section>
    );
  }

  if (!info) {
    return (
      <section className="order-detail__section" aria-label={t("label")}>
        <p role="status">{t("loading")}</p>
      </section>
    );
  }

  async function copyContent(content: string) {
    try {
      await navigator.clipboard.writeText(content);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }

  return (
    <section className="order-detail__section" aria-labelledby="transfer-heading">
      <h2 id="transfer-heading">{t("title")}</h2>
      <div className="transfer-panel">
        {qrFailed ? (
          <p className="transfer-panel__qr-missing">
            {t("qrMissing")}
          </p>
        ) : (
          // eslint-disable-next-line @next/next/no-img-element -- external QR image, never cached
          <img
            className="transfer-panel__qr"
            src={info.qrUrl}
            alt={t("qrAlt", {
              amount: format.price(info.remainingAmount),
              content: info.transferContent,
            })}
            onError={() => setQrFailed(true)}
          />
        )}
        <div>
          <p>{t("bank", { bank: info.bank })}</p>
          <p>{t("accountNumber", { number: info.accountNumber })}</p>
          {info.accountHolder && <p>{t("accountHolder", { name: info.accountHolder })}</p>}
          <p>
            {t.rich("amount", { amount: format.price(info.remainingAmount), strong })}
          </p>
          <p>
            {t.rich("content", { content: info.transferContent, strong })}{" "}
            <button
              type="button"
              className="btn btn--outline btn--small"
              onClick={() => void copyContent(info.transferContent)}
            >
              {t(copied ? "copied" : "copy")}
            </button>
          </p>
          <p>{t("keepContent")}</p>
          {info.receivedAmount > 0 && (
            <p role="status">
              {t("partlyPaid", {
                received: format.price(info.receivedAmount),
                total: format.price(info.amount),
              })}
            </p>
          )}
          {secondsLeft !== null && (
            <p>
              {t.rich("timeLeft", {
                time: `${Math.floor(secondsLeft / 60)}:${String(secondsLeft % 60).padStart(2, "0")}`,
                strong,
              })}
            </p>
          )}
        </div>
      </div>
    </section>
  );
}
