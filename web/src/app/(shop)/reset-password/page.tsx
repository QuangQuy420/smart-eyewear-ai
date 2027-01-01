"use client";

import { useTranslations } from "next-intl";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState, type FormEvent } from "react";
import { useLocalizedState } from "@/i18n/useLocalizedState";
import { resetPassword, ApiError } from "@/lib/api";

export default function ResetPasswordPage() {
    return (
        <Suspense fallback={null}>
            <ResetPasswordForm />
        </Suspense>
    );
}

function ResetPasswordForm() {
    const t = useTranslations("shop.auth");
    const searchParams = useSearchParams();

    const tokenFromUrl = searchParams.get("token") ?? "";

    const [token, setToken] = useState(tokenFromUrl);
    const [newPassword, setNewPassword] = useState("");
    const [confirmPassword, setConfirmPassword] =
        useState("");

    const [submitting, setSubmitting] = useState(false);
    const [error, setError] = useLocalizedState("");
    const [message, setMessage] = useLocalizedState("");

    async function handleSubmit(
        event: FormEvent<HTMLFormElement>,
    ) {
        event.preventDefault();

        setError("");
        setMessage("");

        if (!token.trim()) {
            setError(t("reset.codeRequired"));
            return;
        }

        if (newPassword.length < 8) {
            setError(t("newPasswordTooShort"));
            return;
        }

        if (newPassword !== confirmPassword) {
            setError(t("passwordMismatch"));
            return;
        }

        setSubmitting(true);

        try {
            const response = await resetPassword({
                token: token.trim(),
                newPassword,
            });

            setNewPassword("");
            setConfirmPassword("");

            setMessage(
                response.message ??
                t("reset.success"),
            );
        } catch (err) {
            setError(
                err instanceof ApiError
                    ? err.message
                    : t("reset.failed"),
            );
        } finally {
            setSubmitting(false);
        }
    }

    return (
        <main className="auth-page">
            <section className="auth-card">
                <p className="auth-card__eyebrow">
                    {t("security")}
                </p>

                <h1 className="auth-card__title">
                    {t("reset.title")}
                </h1>

                <p className="auth-card__subtitle">
                    {t("reset.subtitle")}
                </p>

                <form
                    className="auth-form"
                    onSubmit={handleSubmit}
                    noValidate
                >
                    <label htmlFor="reset-token">
                        {t("reset.code")}
                        <input
                            id="reset-token"
                            type="text"
                            value={token}
                            onChange={(event) =>
                                setToken(event.target.value)
                            }
                            autoComplete="off"
                        />
                    </label>

                    <label htmlFor="reset-new-password">
                        {t("newPassword")}
                        <input
                            id="reset-new-password"
                            type="password"
                            value={newPassword}
                            onChange={(event) =>
                                setNewPassword(event.target.value)
                            }
                            autoComplete="new-password"
                            minLength={8}
                        />
                    </label>

                    <label htmlFor="reset-confirm-password">
                        {t("confirmNewPassword")}
                        <input
                            id="reset-confirm-password"
                            type="password"
                            value={confirmPassword}
                            onChange={(event) =>
                                setConfirmPassword(event.target.value)
                            }
                            autoComplete="new-password"
                            minLength={8}
                        />
                    </label>

                    <button type="submit" disabled={submitting}>
                        {submitting
                            ? t("updating")
                            : t("reset.submit")}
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