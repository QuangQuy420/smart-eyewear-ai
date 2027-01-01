"use client";

import { useTranslations } from "next-intl";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { useCart } from "@/hooks/useCart";
import { LanguageSwitcher } from "@/components/common/LanguageSwitcher";
import { Logo } from "@/components/common/Logo";
import { ApiError, getMyProfile } from "@/lib/api";
import { defaultAdminPath } from "@/lib/auth/admin-access";
import {
    getAccessToken,
    removeAccessToken,
} from "@/lib/auth/session";
import { siteInfo } from "@/lib/site-info";

const NAV_LINKS = [
    { href: "/", label: "products" },
    { href: "/face-analysis", label: "faceAnalysis" },
    { href: "/try-on", label: "tryOn" },
    { href: "/wishlist", label: "wishlist" },
    { href: "/about", label: "about" },
    { href: "/contact", label: "contact" },
] as const;

// "/" only matches the exact catalog root; every other tab also covers its sub-routes
// (e.g. "/admin/orders" should still highlight "Admin").
function isNavLinkActive(pathname: string, href: string): boolean {
    if (href === "/") return pathname === "/";
    return pathname === href || pathname.startsWith(`${href}/`);
}

export function Header() {
    const t = useTranslations("shop.header");
    const site = useTranslations("common.site");
    const router = useRouter();
    const pathname = usePathname();
    const menuRef = useRef<HTMLDivElement>(null);

    // Starts false to match the server-rendered markup (no `window` there), then syncs the
    // real value in the effect below — reading localStorage during the initializer instead
    // would make the client's first render diverge from the server's and trigger a hydration
    // mismatch.
    const [authenticated, setAuthenticated] = useState(false);

    // Permissions are only known once we've fetched the profile — null covers both "not
    // logged in" and "not fetched yet", so the Admin tab stays hidden until we're sure.
    const [permissions, setPermissions] = useState<string[] | null>(null);

    // Same fallback convention as profile/page.tsx: fullName if set, else username.
    const [displayName, setDisplayName] = useState<string | null>(null);

    const [menuOpen, setMenuOpen] = useState(false);

    // useCart() reads the access token itself and no-ops (empty cart, no fetch) when there
    // isn't one, so it's safe to call unconditionally here — it already skips cart endpoint
    // calls for a logged-out user.
    const { totalQuantity } = useCart();

    // First admin page the user's permissions open; null hides the "Admin" link.
    const adminHref = permissions ? defaultAdminPath(permissions) : null;

    useEffect(() => {
        function syncAuthState() {
            const token = getAccessToken();
            setAuthenticated(Boolean(token));

            if (!token) {
                setPermissions(null);
                setDisplayName(null);
                return;
            }

            void getMyProfile(token)
                .then((response) => {
                    setPermissions(response.data.permissions ?? null);
                    setDisplayName(response.data.fullName || response.data.username);
                })
                // A 401 (expired / revoked token) is handled by apiFetch: it clears the token,
                // which fires `auth-change` and re-runs this sync as signed out.
                .catch((error) => {
                    if (!(error instanceof ApiError)) throw error;
                    setPermissions(null);
                    setDisplayName(null);
                });
        }

        function handleOutsideClick(event: MouseEvent) {
            if (
                menuRef.current &&
                !menuRef.current.contains(event.target as Node)
            ) {
                setMenuOpen(false);
            }
        }

        syncAuthState();

        window.addEventListener("auth-change", syncAuthState);
        document.addEventListener("mousedown", handleOutsideClick);

        return () => {
            window.removeEventListener("auth-change", syncAuthState);
            document.removeEventListener(
                "mousedown",
                handleOutsideClick,
            );
        };
    }, []);

    function handleLogout() {
        removeAccessToken();
        setAuthenticated(false);
        setPermissions(null);
        setDisplayName(null);
        setMenuOpen(false);
        router.push("/login");
        router.refresh();
    }

    return (
        // The wrapper (not .site-header) is sticky, so the top info bar and the 3-column header
        // grid stay together without adding a 4th grid child.
        <div className="site-header-wrap">
        <div className="site-topbar">
            <div className="site-topbar__inner">
                <p className="site-topbar__slogan">{site("slogan")}</p>
                <ul className="site-topbar__info">
                    <li>
                        {t.rich("hotline", {
                            hotline: siteInfo.hotline,
                            link: (chunks) => (
                                <a href={siteInfo.hotlineHref} className="site-topbar__link">
                                    {chunks}
                                </a>
                            ),
                        })}
                    </li>
                    <li className="site-topbar__item--secondary">
                        {t.rich("email", {
                            email: siteInfo.email,
                            link: (chunks) => (
                                <a href={`mailto:${siteInfo.email}`} className="site-topbar__link">
                                    {chunks}
                                </a>
                            ),
                        })}
                    </li>
                    <li className="site-topbar__item--secondary">
                        {t("workingHours", { hours: site("workingHours") })}
                    </li>
                </ul>
                <LanguageSwitcher className="language-switcher--dark" />
            </div>
        </div>
        <header className="site-header">
            <Link href="/" className="site-logo">
                <Logo />
            </Link>

            <nav className="site-nav" aria-label={t("mainNavigation")}>
                {NAV_LINKS.map(({ href, label }) => {
                    const active = isNavLinkActive(pathname, href);
                    return (
                        <Link
                            key={href}
                            href={href}
                            className={`site-nav__link${active ? " site-nav__link--active" : ""}`}
                            aria-current={active ? "page" : undefined}
                        >
                            {t(label)}
                        </Link>
                    );
                })}

                {authenticated && adminHref && (
                    <Link
                        href={adminHref}
                        className={`site-nav__link${isNavLinkActive(pathname, "/admin") ? " site-nav__link--active" : ""}`}
                        aria-current={isNavLinkActive(pathname, "/admin") ? "page" : undefined}
                    >
                        {t("admin")}
                    </Link>
                )}
            </nav>

            <div className="site-header__actions">
                {authenticated ? (
                    <div
                        className="account-menu"
                        ref={menuRef}
                    >
                        <button
                            type="button"
                            className="account-menu__trigger"
                            onClick={() =>
                                setMenuOpen((current) => !current)
                            }
                            aria-expanded={menuOpen}
                            aria-haspopup="menu"
                        >
              <span className="account-menu__avatar">
                {(displayName ?? "U").charAt(0).toUpperCase()}
              </span>

                            <span className="account-menu__label">
                {displayName ?? t("account")}
              </span>

                            <svg
                                className={`account-menu__chevron ${
                                    menuOpen
                                        ? "account-menu__chevron--open"
                                        : ""
                                }`}
                                width="16"
                                height="16"
                                viewBox="0 0 24 24"
                                fill="none"
                                stroke="currentColor"
                                strokeWidth="2"
                                aria-hidden="true"
                            >
                                <path d="m6 9 6 6 6-6" />
                            </svg>
                        </button>

                        {menuOpen && (
                            <div
                                className="account-menu__dropdown"
                                role="menu"
                            >
                                <Link
                                    href="/profile"
                                    className="account-menu__item"
                                    role="menuitem"
                                    onClick={() => setMenuOpen(false)}
                                >
                  <span className="account-menu__icon">
                    👤
                  </span>
                                    {t("profile")}
                                </Link>

                                <Link
                                    href="/orders"
                                    className="account-menu__item"
                                    role="menuitem"
                                    onClick={() => setMenuOpen(false)}
                                >
                  <span className="account-menu__icon">
                    📦
                  </span>
                                    {t("orders")}
                                </Link>

                                <Link
                                    href="/change-password"
                                    className="account-menu__item"
                                    role="menuitem"
                                    onClick={() => setMenuOpen(false)}
                                >
                  <span className="account-menu__icon">
                    🔒
                  </span>
                                    {t("changePassword")}
                                </Link>

                                <div className="account-menu__divider" />

                                <button
                                    type="button"
                                    className="account-menu__item account-menu__item--danger"
                                    onClick={handleLogout}
                                    role="menuitem"
                                >
                  <span className="account-menu__icon">
                    ↪
                  </span>
                                    {t("logOut")}
                                </button>
                            </div>
                        )}
                    </div>
                ) : (
                    <div className="auth-actions">
                        <Link
                            href="/login"
                            className="site-nav__link"
                        >
                            {t("logIn")}
                        </Link>

                        <Link
                            href="/register"
                            className="header-register-button"
                        >
                            {t("signUp")}
                        </Link>
                    </div>
                )}

                <Link
                    href="/cart"
                    className="cart-icon-button"
                    aria-label={t("cart")}
                >
                    <svg
                        width="18"
                        height="18"
                        viewBox="0 0 24 24"
                        fill="none"
                        stroke="currentColor"
                        strokeWidth="1.8"
                        aria-hidden="true"
                    >
                        <path d="M3 6h18l-1.5 12a2 2 0 0 1-2 2H6.5a2 2 0 0 1-2-2L3 6z" />
                        <path d="M8 10V6a4 4 0 1 1 8 0v4" />
                    </svg>

                    <span className="cart-icon-button__badge">
            {totalQuantity}
          </span>
                </Link>
            </div>
        </header>
        </div>
    );
}
