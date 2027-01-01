import { useTranslations } from "next-intl";
import Link from "next/link";
import { Logo } from "@/components/common/Logo";
import { siteInfo } from "@/lib/site-info";

const SHOP_LINKS = [
  { href: "/", label: "allProducts" },
  { href: "/face-analysis", label: "faceAnalysis" },
  { href: "/try-on", label: "tryOn" },
  { href: "/wishlist", label: "wishlist" },
] as const;

// The policies are FAQ items on /contact; these anchors match the FAQ ids there.
const SUPPORT_LINKS = [
  { href: "/contact#faq-returns", label: "returns" },
  { href: "/contact#faq-warranty", label: "warranty" },
  { href: "/contact#faq-shipping", label: "shipping" },
  { href: "/contact#faq-photo-privacy", label: "photoPrivacy" },
  { href: "/contact#faq", label: "faq" },
] as const;

export function Footer() {
  const t = useTranslations("shop.footer");
  const site = useTranslations("common.site");
  const header = useTranslations("shop.header");

  return (
    <footer className="site-footer">
      <div className="site-footer__grid">
        <div className="site-footer__brand">
          <Link href="/" className="site-footer__logo" aria-label={t("home", { name: siteInfo.name })}>
            <Logo variant="dark" />
          </Link>
          <p className="site-footer__intro">{site("intro")}</p>
        </div>

        <nav className="site-footer__column" aria-label={t("shopping")}>
          <h2 className="site-footer__heading">{t("shopping")}</h2>
          <ul className="site-footer__links">
            {SHOP_LINKS.map((link) => (
              <li key={link.href}>
                <Link href={link.href} className="site-footer__link">
                  {t(link.label)}
                </Link>
              </li>
            ))}
          </ul>
        </nav>

        <nav className="site-footer__column" aria-label={t("support")}>
          <h2 className="site-footer__heading">{t("support")}</h2>
          <ul className="site-footer__links">
            {SUPPORT_LINKS.map((link) => (
              <li key={link.href}>
                <Link href={link.href} className="site-footer__link">
                  {t(link.label)}
                </Link>
              </li>
            ))}
          </ul>
        </nav>

        <div className="site-footer__column">
          <h2 className="site-footer__heading">{t("contact")}</h2>
          <ul className="site-footer__links site-footer__contact">
            <li>{site("address")}</li>
            <li>
              {header.rich("hotline", {
                hotline: siteInfo.hotline,
                link: (chunks) => (
                  <a href={siteInfo.hotlineHref} className="site-footer__link">
                    {chunks}
                  </a>
                ),
              })}
            </li>
            <li>
              {header.rich("email", {
                email: siteInfo.email,
                link: (chunks) => (
                  <a href={`mailto:${siteInfo.email}`} className="site-footer__link">
                    {chunks}
                  </a>
                ),
              })}
            </li>
            <li>{site("workingHours")}</li>
          </ul>
        </div>
      </div>

      <div className="site-footer__bottom">
        <div className="site-footer__trust">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
            <path d="M12 2l8 4v6c0 5-3.4 8.5-8 10-4.6-1.5-8-5-8-10V6l8-4z" />
          </svg>
          <p>{t("photoNote")}</p>
        </div>
        <p className="site-footer__copyright">
          {t("copyright", { year: String(new Date().getFullYear()), name: siteInfo.name })}
        </p>
      </div>
    </footer>
  );
}
