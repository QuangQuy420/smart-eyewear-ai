"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";
import {
    ApiError,
    assignRoleToUser,
    listRoles,
    listUsers,
    removeRoleFromUser,
    type AdminUser,
} from "@/lib/api";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { Pagination } from "@/components/common/Pagination";
import { usePageParam } from "@/hooks/usePageParam";
import { useLocalizedState } from "@/i18n/useLocalizedState";
import { getAccessToken } from "@/lib/auth/session";
import type { Role } from "@/types/user";

const PAGE_SIZE = 20;

// Users with their roles, and a modal per user that assigns and removes roles.
export default function AdminUsersPage() {
    const t = useTranslations("admin");
    const [users, setUsers] = useState<AdminUser[]>([]);
    const [page, setPage] = usePageParam();
    const [totalPages, setTotalPages] = useState(1);
    const [isLoading, setIsLoading] = useState(true);
    const [loadError, setLoadError] = useState<string | null>(null);

    const [roles, setRoles] = useState<Role[]>([]);
    const [rolesError, setRolesError] = useState<string | null>(null);

    const [managingUser, setManagingUser] = useState<AdminUser | null>(null);

    useEffect(() => {
        let cancelled = false;

        async function runEffect() {
            setIsLoading(true);
            setLoadError(null);

            const token = getAccessToken();
            if (!token) {
                if (!cancelled) {
                    setLoadError(t("common.loginRequired"));
                    setIsLoading(false);
                }
                return;
            }

            try {
                const response = await listUsers(token, page, PAGE_SIZE);
                if (!cancelled) {
                    setUsers(response.data);
                    setTotalPages(response.meta.totalPages);
                }
            } catch (err) {
                if (!cancelled) {
                    setLoadError(
                        err instanceof ApiError
                            ? err.message
                            : t("users.loadFailed"),
                    );
                }
            } finally {
                if (!cancelled) setIsLoading(false);
            }
        }

        void runEffect();

        return () => {
            cancelled = true;
        };
    }, [page, t]);

    useEffect(() => {
        let cancelled = false;

        async function loadRoles() {
            const token = getAccessToken();
            if (!token) return;
            try {
                // Role picker options: ask for the API max so every role shows up.
                const response = await listRoles(token, { limit: 100 });
                if (!cancelled) {
                    setRoles(response.data);
                    setRolesError(null);
                }
            } catch (err) {
                if (!cancelled) {
                    setRolesError(
                        err instanceof ApiError
                            ? err.message
                            : t("users.rolesLoadFailed"),
                    );
                }
            }
        }

        void loadRoles();

        return () => {
            cancelled = true;
        };
    }, [t]);

    return (
        <>
            <header className="admin-header">
                <div className="admin-header__title">{t("users.title")}</div>
                <div className="admin-header__avatar">AD</div>
            </header>

            <section className="admin-content">
                {rolesError && <ErrorState message={rolesError} />}

                {isLoading && <LoadingState label={t("users.loading")} />}
                {!isLoading && loadError && <ErrorState message={loadError} />}
                {!isLoading && !loadError && (
                    <div className="admin-table">
                        <div className="admin-table__row admin-table__row--users admin-table__row--head">
                            <span>{t("users.email")}</span>
                            <span>{t("users.username")}</span>
                            <span>{t("users.roles")}</span>
                            <span></span>
                        </div>
                        {users.map((user) => (
                            <div key={user.id} className="admin-table__row admin-table__row--users admin-table__row--body">
                                <span>{user.email}</span>
                                <span>{user.username}</span>
                                <span>
                                    {user.roles.length > 0 ? user.roles.join(", ") : t("users.noRoles")}
                                </span>
                                <div className="admin-table__actions">
                                    <button
                                        type="button"
                                        className="btn btn--outline btn--small"
                                        onClick={() => setManagingUser(user)}
                                    >
                                        {t("users.manageRoles")}
                                    </button>
                                </div>
                            </div>
                        ))}
                        {users.length === 0 && (
                            <div className="admin-table__empty">{t("users.empty")}</div>
                        )}
                    </div>
                )}

                {!isLoading && !loadError && (
                    <Pagination page={page} totalPages={totalPages} onPageChange={setPage} />
                )}
            </section>

            {managingUser && (
                <ManageUserRolesModal
                    user={managingUser}
                    roles={roles}
                    onClose={() => setManagingUser(null)}
                    onChanged={async (updatedUser) => {
                        setManagingUser(updatedUser);
                        setUsers((current) =>
                            current.map((u) => (u.id === updatedUser.id ? updatedUser : u)),
                        );
                    }}
                />
            )}
        </>
    );
}

interface ManageUserRolesModalProps {
    user: AdminUser;
    roles: Role[];
    onClose: () => void;
    onChanged: (updatedUser: AdminUser) => void | Promise<void>;
}

function ManageUserRolesModal({ user, roles, onClose, onChanged }: ManageUserRolesModalProps) {
    const t = useTranslations("admin");
    const [submitError, setSubmitError] = useLocalizedState<string | null>(null);
    const [pendingRoleId, setPendingRoleId] = useState<string | null>(null);

    const assignedRoleIds = new Set(
        roles.filter((role) => user.roles.includes(role.name)).map((role) => role.id),
    );

    async function handleToggle(role: Role) {
        const token = getAccessToken();
        if (!token) {
            setSubmitError(t("common.loginRequiredForAction"));
            return;
        }

        setSubmitError(null);
        setPendingRoleId(role.id);
        try {
            const isAssigned = assignedRoleIds.has(role.id);
            const response = isAssigned
                ? await removeRoleFromUser(token, user.id, role.id)
                : await assignRoleToUser(token, user.id, role.id);
            await onChanged(response.data);
        } catch (err) {
            setSubmitError(
                err instanceof ApiError ? err.message : t("users.updateFailed"),
            );
        } finally {
            setPendingRoleId(null);
        }
    }

    return (
        <div className="modal-overlay" role="presentation" onClick={onClose}>
            <div
                className="modal"
                role="dialog"
                aria-modal="true"
                aria-labelledby="manage-user-roles-heading"
                onClick={(event) => event.stopPropagation()}
            >
                <div className="modal__header">
                    <h2 id="manage-user-roles-heading">{t("users.manageRolesOf", { email: user.email })}</h2>
                    <button type="button" className="modal__close" onClick={onClose} aria-label={t("common.close")}>
                        ×
                    </button>
                </div>

                <section aria-label={t("users.chooseRoles")} className="modal__section">
                    <p className="modal__section-label">{t("users.roles")}</p>
                    {roles.length === 0 ? (
                        <p>{t("users.noRolesInSystem")}</p>
                    ) : (
                        <ul className="admin-permission-grid">
                            {roles.map((role) => (
                                <li key={role.id} className="admin-permission-item">
                                    <label className="admin-permission-checkbox">
                                        <input
                                            type="checkbox"
                                            checked={assignedRoleIds.has(role.id)}
                                            disabled={pendingRoleId === role.id}
                                            onChange={() => handleToggle(role)}
                                        />
                                        <span>
                                            <strong>{role.name}</strong>
                                            {role.description && (
                                                <span className="admin-permission-item__description">
                                                    {" "}
                                                    — {role.description}
                                                </span>
                                            )}
                                        </span>
                                    </label>
                                </li>
                            ))}
                        </ul>
                    )}
                </section>

                {submitError && (
                    <p role="alert" className="error-state">
                        {submitError}
                    </p>
                )}

                <div className="modal__actions">
                    <button type="button" className="btn btn--primary" onClick={onClose}>
                        {t("users.done")}
                    </button>
                </div>
            </div>
        </div>
    );
}
