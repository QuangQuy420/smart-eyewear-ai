"use client";

import { useTranslations } from "next-intl";
import Link from "next/link";
import { useState, type FormEvent } from "react";
import { useLocalizedState } from "@/i18n/useLocalizedState";
import { forgotPassword, ApiError } from "@/lib/api";

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export default function ForgotPasswordPage() {
    const t = useTranslations("shop.auth");
    const [email, setEmail] = useState("");
    const [submitting, setSubmitting] = useState(false);
    const [error, setError] = useLocalizedState("");
    const [message, setMessage] = useLocalizedState("");

    async function handleSubmit(
        event: FormEvent<HTMLFormElement>,
    ) {
        event.preventDefault();

        setError("");
        setMessage("");

        const normalizedEmail = email.trim();

        if (!normalizedEmail) {
            setError(t("emailRequired"));
            return;
        }

        if (!EMAIL_PATTERN.test(normalizedEmail)) {
            setError(t("emailInvalid"));
            return;
        }

        setSubmitting(true);

        try {
            const response = await forgotPassword({
                email: normalizedEmail,
            });

            setMessage(
                response.message ??
                t("forgot.success"),
            );
        } catch (err) {
            setError(
                err instanceof ApiError
                    ? err.message
                    : t("forgot.failed"),
            );
        } finally {
            setSubmitting(false);
        }
    }

    return (
        <main className="auth-page">
            <section className="auth-card">
                <p className="auth-card__eyebrow">
                    {t("forgot.eyebrow")}
                </p>

                <h1 className="auth-card__title">
                    {t("forgot.title")}
                </h1>

                <p className="auth-card__subtitle">
                    {t("forgot.subtitle")}
                </p>

                <form
                    className="auth-form"
                    onSubmit={handleSubmit}
                    noValidate
                >
                    <label htmlFor="forgot-password-email">
                        {t("email")}
                        <input
                            id="forgot-password-email"
                            type="email"
                            value={email}
                            onChange={(event) =>
                                setEmail(event.target.value)
                            }
                            autoComplete="email"
                            placeholder="example@gmail.com"
                        />
                    </label>

                    <button type="submit" disabled={submitting}>
                        {submitting
                            ? t("forgot.submitting")
                            : t("forgot.submit")}
                    </button>

                    {message && (
                        <p role="status">{message}</p>
                    )}

                    {error && (
                        <p role="alert" className="error-state">
                            {error}
                        </p>
                    )}
                </form>

                <div className="auth-card__footer">
                    <Link href="/login">
                        {t("backToLogin")}
                    </Link>
                </div>
            </section>
        </main>
    );
}