"use client";

import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";
import { useLocalizedState } from "@/i18n/useLocalizedState";
import { useRouter, useSearchParams } from "next/navigation";
import { login } from "@/lib/api";
import { saveAccessToken } from "@/lib/auth/session";
import { useAuthForm } from "@/hooks/useAuthForm";
import Link from "next/link";

interface FieldErrors {
  identifier?: string;
  password?: string;
}

type Translate = ReturnType<typeof useTranslations<"shop.auth">>;

function validate(
    t: Translate,
    identifier: string,
    password: string,
): FieldErrors {
  const errors: FieldErrors = {};

  if (!identifier.trim()) {
    errors.identifier = t("identifierRequired");
  }

  if (!password) {
    errors.password = t("passwordRequired");
  } else if (password.length < 8) {
    errors.password = t("passwordTooShort");
  }

  return errors;
}

export function LoginForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const t = useTranslations("shop.auth");
  // Set by the change-password page, which signs the user out.
  const passwordChanged = searchParams.get("notice") === "password-changed";

  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [fieldErrors, setFieldErrors] =
      useLocalizedState<FieldErrors>({});

  const {
    isSubmitting,
    error,
    submit,
  } = useAuthForm(login);

  async function handleSubmit(
      event: FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();

    const errors = validate(t, identifier, password);
    setFieldErrors(errors);

    if (Object.keys(errors).length > 0) {
      return;
    }

    const response = await submit({
      identifier,
      password,
    });

    if (!response) {
      return;
    }

    const token =
        response.data.accessToken ??
        response.data.token;

    if (!token) {
      return;
    }

    saveAccessToken(token);
    router.push("/");
    router.refresh();
  }

  return (
      <form
          className="auth-form"
          onSubmit={handleSubmit}
          noValidate
      >
        {passwordChanged && (
            <p role="status">
              {t("login.passwordChanged")}
            </p>
        )}

        <label htmlFor="login-identifier">
          {t("login.identifier")}
          <input
              id="login-identifier"
              type="text"
              value={identifier}
              onChange={(event) =>
                  setIdentifier(event.target.value)
              }
              autoComplete="username"
          />

          {fieldErrors.identifier && (
              <span className="field-error">
            {fieldErrors.identifier}
          </span>
          )}
        </label>

        <label htmlFor="login-password">
          {t("password")}
          <input
              id="login-password"
              type="password"
              value={password}
              onChange={(event) =>
                  setPassword(event.target.value)
              }
              autoComplete="current-password"
          />
          <div className="auth-form__options">
            <Link href="/forgot-password">
              {t("login.forgotPassword")}
            </Link>
          </div>

          {fieldErrors.password && (
              <span className="field-error">
            {fieldErrors.password}
          </span>
          )}
        </label>

        <button type="submit" disabled={isSubmitting}>
          {isSubmitting
              ? t("login.submitting")
              : t("login.submit")}
        </button>

        {error && (
            <p role="alert" className="error-state">
              {error}
            </p>
        )}
      </form>
  );
}