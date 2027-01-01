import type { Metadata } from "next";
import { useTranslations } from "next-intl";
import { getTranslations } from "next-intl/server";
import { siteInfo } from "@/lib/site-info";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("shop.contact");
  return { title: t("metaTitle") };
}

// Also the anchors used in the footer (/contact#faq-returns, ...): keep them in sync with
// SUPPORT_LINKS in components/layout/Footer.tsx.
const FAQ_ITEMS = [
  "returns",
  "warranty",
  "shipping",
  "photo-privacy",
  "ai-chat",
  "choosing-frames",
  "payment",
] as const;

// The FAQ items open and close with native <details>, so the page needs no client JS.
export default function ContactPage() {
  const t = useTranslations("shop.contact");
  const site = useTranslations("common.site");

  return (
    <div className="info-page">
      <section className="info-page__hero">
        <p className="info-page__eyebrow">{t("eyebrow")}</p>
        <h1 className="info-page__title">{t("title")}</h1>
        <p className="info-page__text">{t("intro", { name: siteInfo.name })}</p>
      </section>

      <section className="info-page__section" aria-labelledby="contact-info">
        <h2 id="contact-info" className="info-page__heading">{t("infoTitle")}</h2>
        <div className="contact-info">
          <div className="contact-info__item">
            <span className="contact-info__icon" aria-hidden="true">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
                <path d="M12 21s-7-6.1-7-11.2a7 7 0 0 1 14 0C19 14.9 12 21 12 21z" />
                <circle cx="12" cy="9.8" r="2.5" />
              </svg>
            </span>
            <div className="contact-info__body">
              <h3 className="contact-info__label">{t("address")}</h3>
              <p className="contact-info__value">{site("address")}</p>
              <p className="contact-info__note">{t("addressNote")}</p>
            </div>
          </div>
          <div className="contact-info__item">
            <span className="contact-info__icon" aria-hidden="true">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
                <path d="M5 4h3.5l1.5 4.5-2 1.5a12 12 0 0 0 6 6l1.5-2 4.5 1.5V19a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2z" />
              </svg>
            </span>
            <div className="contact-info__body">
              <h3 className="contact-info__label">{t("hotline")}</h3>
              <p className="contact-info__value">
                <a href={siteInfo.hotlineHref}>{siteInfo.hotline}</a>
              </p>
              <p className="contact-info__note">{t("hotlineNote")}</p>
            </div>
          </div>
          <div className="contact-info__item">
            <span className="contact-info__icon" aria-hidden="true">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
                <rect x="3" y="5" width="18" height="14" rx="2" />
                <path d="m3.5 7 8.5 6 8.5-6" />
              </svg>
            </span>
            <div className="contact-info__body">
              <h3 className="contact-info__label">{t("email")}</h3>
              <p className="contact-info__value">
                <a href={`mailto:${siteInfo.email}`}>{siteInfo.email}</a>
              </p>
              <p className="contact-info__note">{t("emailNote")}</p>
            </div>
          </div>
          <div className="contact-info__item">
            <span className="contact-info__icon" aria-hidden="true">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
                <circle cx="12" cy="12" r="9" />
                <path d="M12 7v5l3 2" />
              </svg>
            </span>
            <div className="contact-info__body">
              <h3 className="contact-info__label">{t("workingHours")}</h3>
              <p className="contact-info__value">{site("workingHours")}</p>
              <p className="contact-info__note">{t("workingHoursNote")}</p>
            </div>
          </div>
        </div>
      </section>

      <section id="faq" className="info-page__section" aria-labelledby="faq-heading">
        <h2 id="faq-heading" className="info-page__heading">{t("faqTitle")}</h2>
        <div className="faq-list">
          {FAQ_ITEMS.map((item) => (
            <details key={item} id={`faq-${item}`} className="faq-item">
              <summary className="faq-item__question">{t(`faq.${item}.question`)}</summary>
              <p className="faq-item__answer">
                {t(`faq.${item}.answer`, { cards: siteInfo.paymentMethods.join(", ") })}
              </p>
            </details>
          ))}
        </div>
      </section>
    </div>
  );
}
