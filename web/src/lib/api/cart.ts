import type {
  AddCartItemPayload,
  Cart,
  CartRefreshResult,
  UpdateCartItemPayload,
} from "@/types/cart";
import { authHeaders } from "./auth-headers";
import { apiFetch, apiFetchData } from "./client";

// api-gateway forwards these to order-service with the userId from the caller's verified JWT, so it
// is never passed from here.

export function getCart(token: string): Promise<Cart> {
  return apiFetchData<Cart>("/cart", {
    method: "GET",
    headers: authHeaders(token),
  });
}

// Re-syncs every cart item with product-service (price, name, image, availability) and returns
// the refreshed cart plus the variants whose price or availability changed. Called by
// CheckoutPage on mount and right before placing the order.
export function refreshCart(token: string): Promise<CartRefreshResult> {
  return apiFetchData<CartRefreshResult>("/cart/refresh", {
    method: "POST",
    headers: authHeaders(token),
  });
}

export function addCartItem(token: string, payload: AddCartItemPayload): Promise<Cart> {
  return apiFetchData<Cart>("/cart/items", {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify(payload),
  });
}

export function updateCartItem(
  token: string,
  variantId: string,
  payload: UpdateCartItemPayload,
): Promise<Cart> {
  return apiFetchData<Cart>(`/cart/items/${encodeURIComponent(variantId)}`, {
    method: "PUT",
    headers: authHeaders(token),
    body: JSON.stringify(payload),
  });
}

export function removeCartItem(token: string, variantId: string): Promise<Cart> {
  return apiFetchData<Cart>(`/cart/items/${encodeURIComponent(variantId)}`, {
    method: "DELETE",
    headers: authHeaders(token),
  });
}

export function clearCart(token: string): Promise<void> {
  return apiFetch<void>("/cart", {
    method: "DELETE",
    headers: authHeaders(token),
  });
}
