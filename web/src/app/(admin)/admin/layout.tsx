"use client";

import { useTranslations } from "next-intl";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Suspense } from "react";
import { AdminGuard, useAdminProfile } from "@/components/admin/AdminGuard";
import { LanguageSwitcher } from "@/components/common/LanguageSwitcher";
import { LoadingState } from "@/components/common/LoadingState";
import { Logo } from "@/components/common/Logo";
import { visibleAdminPages } from "@/lib/auth/admin-access";
import { removeAccessToken } from "@/lib/auth/session";
import { siteInfo } from "@/lib/site-info";

export default function AdminLayout({
                                      children,
                                    }: Readonly<{
  children: React.ReactNode;
}>) {
  const pathname = usePathname();
  const router = useRouter();

  function handleLogout() {
    removeAccessToken();
    router.replace("/login");
    router.refresh();
  }

  return <AdminGuard><AdminLayoutContent pathname={pathname} onLogout={handleLogout}>{children}</AdminLayoutContent></AdminGuard>;
}

function AdminLayoutContent({
  children,
  pathname,
  onLogout,
}: {
  children: React.ReactNode;
  pathname: string;
  onLogout: () => void;
}) {
  const t = useTranslations("admin");
  const profile = useAdminProfile();
  // Only the pages the user's permissions open — same table AdminGuard checks.
  const navItems = visibleAdminPages(profile?.permissions ?? []);
  // Same fallback convention as Header.tsx: fullName if set, else username.
  const displayName = profile ? profile.fullName || profile.username : null;

  return (
        <div className="admin-shell">
          <aside className="admin-sidebar">
            <div className="admin-sidebar__brand">
              <Logo variant="dark" />
              <div className="admin-sidebar__subtitle">
                {t("shell.subtitle")}
              </div>
            </div>

            <nav className="admin-sidebar__nav">
              {navItems.map((item) => {
                // "/admin" (the dashboard) is a prefix of every other admin route, so it needs an
                // exact match — otherwise it would also light up on /admin/products etc.
                const active =
                    item.href === "/admin"
                        ? pathname === "/admin"
                        : pathname.startsWith(item.href);

                return (
                    <Link
                        key={item.href}
                        href={item.href}
                        className={`admin-sidebar__link${
                            active
                                ? " admin-sidebar__link--active"
                                : ""
                        }`}
                    >
                      {t(`nav.${item.labelKey}`)}
                    </Link>
                );
              })}
            </nav>

            <div className="admin-sidebar__footer">
              <Link
                  href="/"
                  className="admin-sidebar__link"
              >
                {t("shell.backToStore")}
              </Link>

              <button
                  type="button"
                  className="admin-sidebar__logout"
                  onClick={onLogout}
              >
                {t("shell.logOut")}
              </button>
            </div>
          </aside>

          <div className="admin-main">
            {/* Shared top bar — pages keep their own .admin-header title row below it. */}
            <div className="admin-topbar">
              <LanguageSwitcher />
              <Link href="/" className="admin-topbar__store-link">
                {t("shell.viewStore")}
              </Link>
              {profile && (
                <div className="admin-topbar__user">
                  <span className="admin-topbar__avatar" aria-hidden="true">
                    {(displayName || "A").charAt(0).toUpperCase()}
                  </span>
                  <span className="admin-topbar__identity">
                    <span className="admin-topbar__name">{displayName}</span>
                    <span className="admin-topbar__email">{profile.email}</span>
                  </span>
                </div>
              )}
            </div>

            {/* Admin list pages read `?page=` via useSearchParams() (usePageParam), which Next.js
                requires to sit inside a Suspense boundary. */}
            <Suspense fallback={<LoadingState label={t("common.loading")} />}>
              {children}
            </Suspense>

            {/* margin-top: auto keeps it at the bottom on short pages. */}
            <footer className="admin-footer">
              <span>
                {t("shell.footer", { year: new Date().getFullYear(), name: siteInfo.name })}
              </span>
              <span>
                {t.rich("shell.support", {
                  email: siteInfo.supportEmail,
                  link: (chunks) => <a href={`mailto:${siteInfo.supportEmail}`}>{chunks}</a>,
                })}
              </span>
            </footer>
          </div>
        </div>
  );
}
