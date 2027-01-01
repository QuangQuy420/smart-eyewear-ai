"use client";

import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { useLocalizedState } from "@/i18n/useLocalizedState";
import { changePassword } from "@/lib/api";
import {
    getAccessToken,
    removeAccessToken,
} from "@/lib/auth/session";
import { ApiError } from "@/lib/api";

export default function ChangePasswordPage() {
    const t = useTranslations("shop.auth");
    const router = useRouter();

    const [currentPassword, setCurrentPassword] =
        useState("");
    const [newPassword, setNewPassword] =
        useState("");
    const [confirmPassword, setConfirmPassword] =
        useState("");

    const [submitting, setSubmitting] =
        useState(false);
    const [error, setError] = useLocalizedState("");

    async function handleSubmit(
        event: FormEvent<HTMLFormElement>,
    ) {
        event.preventDefault();

        setError("");

        if (newPassword.length < 8) {
            setError(t("newPasswordTooShort"));
            return;
        }

        if (newPassword !== confirmPassword) {
            setError(t("passwordMismatch"));
            return;
        }

        const token = getAccessToken();

        if (!token) {
            router.replace("/login");
            return;
        }

        setSubmitting(true);

        try {
            await changePassword(token, {
                currentPassword,
                newPassword,
            });

            // The password change revokes the current token: sign out and ask the user
            // to log in again with the new password.
            removeAccessToken();
            router.replace("/login?notice=password-changed");
        } catch (err) {
            setError(
                err instanceof ApiError
                    ? err.message
                    : t("change.failed"),
            );
        } finally {
            setSubmitting(false);
        }
    }

    return (
        <main className="password-page">
        <section className="password-card">
        <p className="password-card__eyebrow">
            {t("security")}
    </p>

    <h1>{t("change.title")}</h1>

    <p className="password-card__description">
        {t("change.subtitle")}
    </p>

    <form
    className="password-form"
    onSubmit={handleSubmit}
        >
        <label>
            {t("currentPassword")}
    <input
    type="password"
    value={currentPassword}
    onChange={(event) =>
    setCurrentPassword(event.target.value)
}
    autoComplete="current-password"
    required
    />
    </label>

    <label>
    {t("newPassword")}
    <input
    type="password"
    value={newPassword}
    onChange={(event) =>
    setNewPassword(event.target.value)
}
    autoComplete="new-password"
    minLength={8}
    required
    />
    </label>

    <label>
    {t("confirmNewPassword")}
    <input
    type="password"
    value={confirmPassword}
    onChange={(event) =>
    setConfirmPassword(event.target.value)
}
    autoComplete="new-password"
    minLength={8}
    required
    />
    </label>

    <button
    type="submit"
    disabled={submitting}
    >
    {submitting
        ? t("updating")
        : t("change.submit")}
    </button>

    {error && (
        <p role="alert" className="error-state">
        {error}
        </p>
    )}
    </form>
    </section>
    </main>
);
}