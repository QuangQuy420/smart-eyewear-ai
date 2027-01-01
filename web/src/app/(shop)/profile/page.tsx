"use client";

import { useTranslations } from "next-intl";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { useLocalizedState } from "@/i18n/useLocalizedState";
import { useStableTranslator } from "@/i18n/useStableTranslator";
import { AddressBook } from "@/components/account/AddressBook";
import { useAddresses } from "@/hooks/useAddresses";
import {
    getFieldErrors,
    getMyProfile,
    updateMyProfile,
} from "@/lib/api";
import { getAccessToken } from "@/lib/auth/session";
import type { UserProfile } from "@/types/user";
import { ApiError } from "@/lib/api";

// Same rules as user-service's UpdateProfileRequest.
const PHONE_PATTERN = /^0\d{9}$/;

interface ProfileFieldErrors {
    fullName?: string;
    phone?: string;
    avatarUrl?: string;
    dateOfBirth?: string;
}

type Translate = ReturnType<typeof useTranslations<"shop.profile">>;

function validateProfile(t: Translate, fullName: string, phone: string): ProfileFieldErrors {
    const errors: ProfileFieldErrors = {};
    const name = fullName.trim();
    if (name && (name.length < 2 || name.length > 50)) {
        errors.fullName = t("fullNameLength");
    }
    if (phone.trim() && !PHONE_PATTERN.test(phone.trim())) {
        errors.phone = t("phoneInvalid");
    }
    return errors;
}

export default function ProfilePage() {
    const t = useTranslations("shop.profile");
    const common = useTranslations("common.actions");
    const auth = useTranslations("shop.auth");
    const stableT = useStableTranslator();
    const router = useRouter();
    const {
        addresses,
        isLoading: isLoadingAddresses,
        error: addressesError,
        refetch: refetchAddresses,
    } = useAddresses();

    const [profile, setProfile] = useState<UserProfile | null>(null);

    const [fullName, setFullName] = useState("");
    const [phone, setPhone] = useState("");
    const [avatarUrl, setAvatarUrl] = useState("");
    const [dateOfBirth, setDateOfBirth] = useState("");

    const [loading, setLoading] = useState(true);
    const [saving, setSaving] = useState(false);

    const [error, setError] = useLocalizedState("");
    const [message, setMessage] = useLocalizedState("");
    const [fieldErrors, setFieldErrors] = useLocalizedState<ProfileFieldErrors>({});

    // After a change of language only a failed load runs again: a loaded profile has no text from the
    // server, and loading it again would undo unsaved changes in the form.
    const loadedRef = useRef(false);

    useEffect(() => {
        if (loadedRef.current) return;

        async function loadProfile() {
            const token = getAccessToken();

            if (!token) {
                router.replace("/login");
                return;
            }

            try {
                const response = await getMyProfile(token);
                const user = response.data;

                loadedRef.current = true;
                setProfile(user);
                setFullName(user.fullName ?? "");
                setPhone(user.phone ?? "");
                setAvatarUrl(user.avatarUrl ?? "");
                setDateOfBirth(user.dateOfBirth ?? "");
            } catch (err) {
                setError(
                    err instanceof ApiError
                        ? err.message
                        : stableT("shop.profile.loadFailed"),
                );
            } finally {
                setLoading(false);
            }
        }

        void loadProfile();
    }, [router, setError, stableT]);

    async function handleUpdateProfile(
        event: FormEvent<HTMLFormElement>,
    ) {
        event.preventDefault();

        const token = getAccessToken();

        if (!token) {
            router.replace("/login");
            return;
        }

        const errors = validateProfile(t, fullName, phone);
        setFieldErrors(errors);
        setError("");
        setMessage("");
        if (Object.keys(errors).length > 0) return;

        setSaving(true);

        try {
            const response = await updateMyProfile(token, {
                fullName,
                phone,
                avatarUrl,
                dateOfBirth: dateOfBirth || undefined,
            });

            setProfile(response.data);
            setMessage(t("saved"));
        } catch (err) {
            const serverErrors = getFieldErrors(err);
            setFieldErrors({
                fullName: serverErrors.fullName,
                phone: serverErrors.phone,
                avatarUrl: serverErrors.avatarUrl,
                dateOfBirth: serverErrors.dateOfBirth,
            });
            setError(
                err instanceof ApiError
                    ? err.message
                    : t("saveFailed"),
            );
        } finally {
            setSaving(false);
        }
    }

    if (loading) {
        return (
            <main className="profile-page">
                <p>{t("loading")}</p>
            </main>
        );
    }

    if (!profile) {
        return (
            <main className="profile-page">
                <p>{error || t("notFound")}</p>
            </main>
        );
    }

    return (
        <main className="profile-page">
            <section className="profile-summary">
                <div>
                    <p className="profile-summary__eyebrow">
                        {t("eyebrow")}
                    </p>

                    <h1>{t("title")}</h1>

                    <p className="profile-summary__description">
                        {t("subtitle")}
                    </p>
                </div>

                <div className="profile-summary__identity">
                    <div className="profile-summary__avatar">
                        {profile.fullName?.trim()?.charAt(0).toUpperCase() ||
                            profile.username.charAt(0).toUpperCase()}
                    </div>

                    <div>
                        <strong>
                            {profile.fullName || profile.username}
                        </strong>
                        <span>{profile.email}</span>
                    </div>
                </div>
            </section>

            <section className="profile-details">
                <h2>{t("account")}</h2>

                <div className="profile-details__grid">
                    <div className="profile-detail">
                        <span>{auth("username")}</span>
                        <strong>{profile.username}</strong>
                    </div>

                    <div className="profile-detail">
                        <span>{auth("email")}</span>
                        <strong>{profile.email}</strong>
                    </div>
                </div>
            </section>

            <section className="profile-edit">
                <div className="profile-section-heading">
                    <div>
                        <h2>{t("editTitle")}</h2>
                        <p>
                            {t("editSubtitle")}
                        </p>
                    </div>
                </div>

                <form
                    className="profile-form"
                    onSubmit={handleUpdateProfile}
                >
                    <label>
                        {auth("fullName")}
                        <input
                            type="text"
                            value={fullName}
                            onChange={(event) =>
                                setFullName(event.target.value)
                            }
                        />
                        {fieldErrors.fullName && (
                            <span className="field-error">{fieldErrors.fullName}</span>
                        )}
                    </label>

                    <label>
                        {auth("phone")}
                        <input
                            type="tel"
                            value={phone}
                            onChange={(event) =>
                                setPhone(event.target.value)
                            }
                        />
                        {fieldErrors.phone && (
                            <span className="field-error">{fieldErrors.phone}</span>
                        )}
                    </label>

                    <label>
                        {t("dateOfBirth")}
                        <input
                            type="date"
                            value={dateOfBirth}
                            onChange={(event) =>
                                setDateOfBirth(event.target.value)
                            }
                        />
                        {fieldErrors.dateOfBirth && (
                            <span className="field-error">{fieldErrors.dateOfBirth}</span>
                        )}
                    </label>

                    <label className="profile-form__full">
                        {t("avatarUrl")}
                        <input
                            type="url"
                            value={avatarUrl}
                            onChange={(event) =>
                                setAvatarUrl(event.target.value)
                            }
                        />
                        {fieldErrors.avatarUrl && (
                            <span className="field-error">{fieldErrors.avatarUrl}</span>
                        )}
                    </label>

                    <div className="profile-form__actions">
                        <button type="submit" disabled={saving}>
                            {saving
                                ? common("saving")
                                : t("save")}
                        </button>
                    </div>

                    {message && (
                        <p role="status">{message}</p>
                    )}

                    {error && (
                        <p role="alert" className="error-state">
                            {error}
                        </p>
                    )}
                </form>
            </section>

            <section className="profile-edit">
                <div className="profile-section-heading">
                    <div>
                        <h2>{t("addressBook")}</h2>
                        <p>{t("addressBookHint")}</p>
                    </div>
                </div>

                <AddressBook
                    mode="manage"
                    addresses={addresses}
                    isLoading={isLoadingAddresses}
                    error={addressesError}
                    onAddressesChange={refetchAddresses}
                />
            </section>
        </main>
    );
}