// Admin-only settings of order-service's checkout-saga reconciliation job: retry interval, stuck
// threshold and max attempts. Calls api-gateway's
// AdminSagaSettingsController (api-gateway/src/routes/orders.controller.ts,
// @Controller('api/admin/saga-settings')), which forwards to order-service's
// /api/v1/admin/saga-settings routes, guarded by JwtGuard + PermissionsGuard +
// saga-settings:manage.

import { authHeaders } from "./auth-headers";
import { apiFetchData } from "./client";

// Returned by both GET and PUT.
export interface SagaSettings {
  intervalMs: number;
  stuckThresholdMinutes: number;
  maxAttempts: number;
  updatedAt: string;
  updatedBy: string | null;
}

// Mirrors api-gateway's UpdateSagaSettingsDto — body for PUT.
export interface UpdateSagaSettingsRequest {
  intervalMs: number;
  stuckThresholdMinutes: number;
  maxAttempts: number;
}

export function getSagaSettings(token: string): Promise<SagaSettings> {
  return apiFetchData<SagaSettings>("/admin/saga-settings", {
    method: "GET",
    headers: authHeaders(token),
  });
}

export function updateSagaSettings(
  token: string,
  payload: UpdateSagaSettingsRequest,
): Promise<SagaSettings> {
  return apiFetchData<SagaSettings>("/admin/saga-settings", {
    method: "PUT",
    headers: authHeaders(token),
    body: JSON.stringify(payload),
  });
}
