import { useTranslations } from "next-intl";
import Link from "next/link";
import { Suspense } from "react";
import { LoginForm } from "@/components/auth/LoginForm";

export default function LoginPage() {
    const t = useTranslations("shop.auth.login");

    return (
        <main className="auth-page">
            <section
                className="auth-card"
                aria-labelledby="login-heading"
            >
                <p className="auth-card__eyebrow">
                    {t("eyebrow")}
                </p>

                <h1
                    id="login-heading"
                    className="auth-card__title"
                >
                    {t("title")}
                </h1>

                <p className="auth-card__subtitle">
                    {t("subtitle")}
                </p>

                {/* LoginForm reads `?notice=` via useSearchParams(), which Next.js requires to
                    sit inside a Suspense boundary. */}
                <Suspense fallback={null}>
                    <LoginForm />
                </Suspense>

                <div className="auth-card__footer">
                    {t.rich("noAccount", {
                        link: (chunks) => <Link href="/register">{chunks}</Link>,
                    })}
                </div>
            </section>
        </main>
    );
}