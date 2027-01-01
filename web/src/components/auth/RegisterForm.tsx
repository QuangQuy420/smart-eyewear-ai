"use client";

import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";
import { useLocalizedState } from "@/i18n/useLocalizedState";
import { useRouter } from "next/navigation";
import { getFieldErrors, register } from "@/lib/api";
import { useAuthForm } from "@/hooks/useAuthForm";

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

interface FieldErrors {
    username?: string;
    fullName?: string;
    email?: string;
    password?: string;
    confirmPassword?: string;
    phone?: string;
}

type Translate = ReturnType<typeof useTranslations<"shop.auth">>;

function validate(
    t: Translate,
    username: string,
    fullName: string,
    email: string,
    password: string,
    confirmPassword: string,
): FieldErrors {
    const errors: FieldErrors = {};

    if (!username.trim()) {
        errors.username = t("usernameRequired");
    }

    if (!fullName.trim()) {
        errors.fullName = t("fullNameRequired");
    }

    if (!email.trim()) {
        errors.email = t("emailRequired");
    } else if (!EMAIL_PATTERN.test(email)) {
        errors.email = t("emailInvalid");
    }

    if (!password) {
        errors.password = t("passwordRequired");
    } else if (password.length < 8) {
        errors.password = t("passwordTooShort");
    }

    if (confirmPassword !== password) {
        errors.confirmPassword = t("passwordMismatch");
    }

    return errors;
}

export function RegisterForm() {
    const t = useTranslations("shop.auth");
    const router = useRouter();

    const [username, setUsername] = useState("");
    const [fullName, setFullName] = useState("");
    const [email, setEmail] = useState("");
    const [phone, setPhone] = useState("");
    const [password, setPassword] = useState("");
    const [confirmPassword, setConfirmPassword] =
        useState("");

    const [fieldErrors, setFieldErrors] =
        useLocalizedState<FieldErrors>({});

    // Server validation errors for a known field are shown next to that field; the
    // general message still comes from useAuthForm.
    async function registerWithFieldErrors(
        payload: Parameters<typeof register>[0],
    ) {
        try {
            return await register(payload);
        } catch (err) {
            const serverErrors = getFieldErrors(err);
            setFieldErrors({
                username: serverErrors.username,
                fullName: serverErrors.fullName,
                email: serverErrors.email,
                password: serverErrors.password,
                phone: serverErrors.phone,
            });
            throw err;
        }
    }

    const {
        isSubmitting,
        error,
        success,
        submit,
    } = useAuthForm(registerWithFieldErrors);

    async function handleSubmit(
        event: FormEvent<HTMLFormElement>,
    ) {
        event.preventDefault();

        const errors = validate(
            t,
            username,
            fullName,
            email,
            password,
            confirmPassword,
        );

        setFieldErrors(errors);

        if (Object.keys(errors).length > 0) {
            return;
        }

        const response = await submit({
            username,
            fullName,
            email,
            phone: phone || undefined,
            password,
        });

        if (!response) {
            return;
        }

        setTimeout(() => {
            router.push("/login");
        }, 700);
    }

    return (
        <form
            className="auth-form"
            onSubmit={handleSubmit}
            noValidate
        >
            <label htmlFor="register-username">
                {t("username")}
                <input
                    id="register-username"
                    type="text"
                    value={username}
                    onChange={(event) =>
                        setUsername(event.target.value)
                    }
                    autoComplete="username"
                />

                {fieldErrors.username && (
                    <span className="field-error">
            {fieldErrors.username}
          </span>
                )}
            </label>

            <label htmlFor="register-full-name">
                {t("fullName")}
                <input
                    id="register-full-name"
                    type="text"
                    value={fullName}
                    onChange={(event) =>
                        setFullName(event.target.value)
                    }
                    autoComplete="name"
                />

                {fieldErrors.fullName && (
                    <span className="field-error">
            {fieldErrors.fullName}
          </span>
                )}
            </label>

            <label htmlFor="register-email">
                {t("email")}
                <input
                    id="register-email"
                    type="email"
                    value={email}
                    onChange={(event) =>
                        setEmail(event.target.value)
                    }
                    autoComplete="email"
                />

                {fieldErrors.email && (
                    <span className="field-error">
            {fieldErrors.email}
          </span>
                )}
            </label>

            <label htmlFor="register-phone">
                {t("phone")}
                <input
                    id="register-phone"
                    type="tel"
                    value={phone}
                    onChange={(event) =>
                        setPhone(event.target.value)
                    }
                    autoComplete="tel"
                />

                {fieldErrors.phone && (
                    <span className="field-error">
            {fieldErrors.phone}
          </span>
                )}
            </label>

            <label htmlFor="register-password">
                {t("password")}
                <input
                    id="register-password"
                    type="password"
                    value={password}
                    onChange={(event) =>
                        setPassword(event.target.value)
                    }
                    autoComplete="new-password"
                />

                {fieldErrors.password && (
                    <span className="field-error">
            {fieldErrors.password}
          </span>
                )}
            </label>

            <label htmlFor="register-confirm-password">
                {t("confirmPassword")}
                <input
                    id="register-confirm-password"
                    type="password"
                    value={confirmPassword}
                    onChange={(event) =>
                        setConfirmPassword(event.target.value)
                    }
                    autoComplete="new-password"
                />

                {fieldErrors.confirmPassword && (
                    <span className="field-error">
            {fieldErrors.confirmPassword}
          </span>
                )}
            </label>

            <button type="submit" disabled={isSubmitting}>
                {isSubmitting
                    ? t("register.submitting")
                    : t("register.submit")}
            </button>

            {error && (
                <p role="alert" className="error-state">
                    {error}
                </p>
            )}

            {success && (
                <p role="status">
                    {t("register.success")}
                </p>
            )}
        </form>
    );
}