import type { Metadata } from "next";
import { useTranslations } from "next-intl";
import { getTranslations } from "next-intl/server";
import Link from "next/link";
import { siteInfo } from "@/lib/site-info";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("shop.about");
  return { title: t("metaTitle") };
}

const TECHNOLOGIES = ["faceAnalysis", "tryOn", "recommendations", "assistant"] as const;

export default function AboutPage() {
  const t = useTranslations("shop.about");
  const site = useTranslations("common.site");

  return (
    <div className="info-page">
      <section className="info-page__hero">
        <p className="info-page__eyebrow">{t("eyebrow")}</p>
        <h1 className="info-page__title">{siteInfo.name}</h1>
        <p className="info-page__lead">{site("slogan")}</p>
        <p className="info-page__text">{site("intro")}</p>
      </section>

      <section className="info-page__section" aria-labelledby="about-mission">
        <h2 id="about-mission" className="info-page__heading">{t("missionTitle")}</h2>
        <p className="info-page__text">{t("mission")}</p>
      </section>

      <section className="info-page__section" aria-labelledby="about-tech">
        <h2 id="about-tech" className="info-page__heading">{t("technologyTitle")}</h2>
        <div className="info-page__cards">
          {TECHNOLOGIES.map((item) => (
            <article key={item} className="info-card">
              <h3 className="info-card__title">{t(`technology.${item}.title`)}</h3>
              <p className="info-card__text">{t(`technology.${item}.text`)}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="info-page__section info-page__privacy" aria-labelledby="about-privacy">
        <h2 id="about-privacy" className="info-page__heading">{t("privacyTitle")}</h2>
        <ul className="info-page__list">
          <li>{t("privacy.instant")}</li>
          <li>{t("privacy.inBrowser")}</li>
          <li>{t("privacy.deletable")}</li>
        </ul>
      </section>

      <section className="info-page__cta">
        <h2 className="info-page__heading">{t("ctaTitle")}</h2>
        <div className="info-page__cta-actions">
          <Link href="/face-analysis" className="btn btn--primary">
            {t("ctaAnalyze")}
          </Link>
          <Link href="/" className="btn btn--outline">
            {t("ctaProducts")}
          </Link>
        </div>
      </section>
    </div>
  );
}
