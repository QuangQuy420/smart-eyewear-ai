"use client";

import { useTranslations } from "next-intl";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { useFormatters } from "@/i18n/useFormatters";
import { useLabels } from "@/i18n/useLabels";
import { useLocalizedState } from "@/i18n/useLocalizedState";
import { useStableTranslator } from "@/i18n/useStableTranslator";
import { AddressBook } from "@/components/account/AddressBook";
import { ErrorState } from "@/components/common/ErrorState";
import { ImageWithFallback } from "@/components/common/ImageWithFallback";
import { LoadingState } from "@/components/common/LoadingState";
import { useAddresses } from "@/hooks/useAddresses";
import { dispatchCartChange, useCart } from "@/hooks/useCart";
import { ApiError, checkout, refreshCart } from "@/lib/api";
import { getAccessToken } from "@/lib/auth/session";
import { PAYMENT_METHODS } from "@/lib/labels";
import { randomUuid } from "@/lib/uuid";
import type { CartRefreshResult } from "@/types/cart";
import type { CheckoutPayload } from "@/types/order";


function parseVariantIds(value: string): string[] {
  return value
    .split(",")
    .map((id) => id.trim())
    .filter((id) => id.length > 0);
}

// True when a refresh changed the price/availability of a selected item, or a selected item is
// now unavailable — the user must re-check the cart before ordering.
function hasSelectedChanges(result: CartRefreshResult, selectedVariantIds: string[]): boolean {
  const priceOrAvailabilityChanged = result.changedVariantIds.some((id) =>
    selectedVariantIds.includes(id),
  );
  const selectedUnavailable = result.cart.items.some(
    (item) => selectedVariantIds.includes(item.variantId) && !item.available,
  );
  return priceOrAvailabilityChanged || selectedUnavailable;
}

// Checks out only the variants the user selected on /cart (the `variantIds` query param, which
// CartPage builds), never the whole cart. order-service removes them from the cart once the order
// is paid.
//
// The chosen address is copied into the payload: an order keeps its own snapshot, so later changes
// in the address book do not affect it.
//
// The cart is re-synced with product-service (refreshCart) on mount and again right before placing
// the order. If the price or availability of a selected item changed, or checkout itself answers
// 409 CART_CHANGED, the order is not placed and the user is sent back to /cart.
export function CheckoutPage() {
  const t = useTranslations("shop.checkout");
  const shop = useTranslations("shop");
  const stableT = useStableTranslator();
  const format = useFormatters();
  const labels = useLabels();
  const router = useRouter();
  const searchParams = useSearchParams();
  const { cart, isLoading, error: cartError } = useCart();
  const {
    addresses,
    isLoading: isLoadingAddresses,
    error: addressesError,
    refetch: refetchAddresses,
  } = useAddresses();

  const variantIdsParam = searchParams.get("variantIds") ?? "";
  const selectedVariantIds = parseVariantIds(variantIdsParam);

  const [selectedAddressId, setSelectedAddressId] = useState<string | null>(null);
  // True while AddressBook shows an unsaved add / edit form.
  const [isEditingAddress, setIsEditingAddress] = useState(false);

  const [note, setNote] = useState("");
  const [paymentMethod, setPaymentMethod] = useState<string>(PAYMENT_METHODS[0]);
  const [submitError, setSubmitError] = useLocalizedState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isRefreshing, setIsRefreshing] = useState(true);
  const [cartChanged, setCartChanged] = useState(false);
  // Idempotency-Key of the last unfinished checkout and the payload it was sent with: a
  // retry with the same payload reuses the key; any change (items, address, note, payment,
  // prices) gets a new one, so the server never sees one key with two different bodies.
  const pendingCheckoutRef = useRef<{ key: string; payload: string } | null>(null);

  useEffect(() => {
    let cancelled = false;

    async function refreshOnMount() {
      const token = getAccessToken();
      if (!token) {
        if (!cancelled) setIsRefreshing(false);
        return;
      }

      try {
        const result = await refreshCart(token);
        if (cancelled) return;
        // The refresh rewrote the stored cart — reload it everywhere (this page, Header badge).
        dispatchCartChange();
        if (hasSelectedChanges(result, parseVariantIds(variantIdsParam))) setCartChanged(true);
      } catch (err) {
        if (!cancelled) {
          setSubmitError(
            err instanceof ApiError ? err.message : stableT("shop.checkout.refreshFailed"),
          );
        }
      } finally {
        if (!cancelled) setIsRefreshing(false);
      }
    }

    void refreshOnMount();

    return () => {
      cancelled = true;
    };
  }, [variantIdsParam, setSubmitError, stableT]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (isEditingAddress) {
      setSubmitError(t("addressFormOpen"));
      return;
    }

    const selectedAddress = addresses.find((address) => address.id === effectiveSelectedAddressId);
    if (!selectedAddress) {
      setSubmitError(t("addressRequired"));
      return;
    }

    const token = getAccessToken();
    if (!token) {
      setSubmitError(t("logInRequired"));
      return;
    }

    // Unit prices of the selected items as shown on screen, captured before the refresh — the
    // background cart sync may already have stored a new price, which the refresh alone won't
    // report as a change.
    const expectedUnitPrices: Record<string, number> = {};
    for (const item of cart?.items ?? []) {
      if (selectedVariantIds.includes(item.variantId)) {
        expectedUnitPrices[item.variantId] = item.unitPrice;
      }
    }

    setIsSubmitting(true);
    setSubmitError(null);
    try {
      const refreshed = await refreshCart(token);
      const displayedPriceChanged = refreshed.cart.items.some(
        (item) =>
          item.variantId in expectedUnitPrices &&
          item.unitPrice !== expectedUnitPrices[item.variantId],
      );
      if (displayedPriceChanged || hasSelectedChanges(refreshed, selectedVariantIds)) {
        setCartChanged(true);
        dispatchCartChange();
        return;
      }

      const payload: CheckoutPayload = {
        receiverName: selectedAddress.receiverName,
        receiverPhone: selectedAddress.receiverPhone,
        shippingAddress: selectedAddress.address,
        note: note.trim() || undefined,
        paymentMethod,
        variantIds: selectedVariantIds,
        expectedUnitPrices,
      };
      const serializedPayload = JSON.stringify(payload);
      if (pendingCheckoutRef.current?.payload !== serializedPayload) {
        pendingCheckoutRef.current = { key: randomUuid(), payload: serializedPayload };
      }

      const result = await checkout(token, payload, pendingCheckoutRef.current.key);
      pendingCheckoutRef.current = null;
      dispatchCartChange();
      router.push(`/orders/${result.orderId}`);
    } catch (err) {
      if (err instanceof ApiError && err.code === "CART_CHANGED") {
        setCartChanged(true);
        dispatchCartChange();
        return;
      }
      setSubmitError(err instanceof ApiError ? err.message : t("failed"));
    } finally {
      setIsSubmitting(false);
    }
  }

  if (isLoading) return <LoadingState label={shop("cart.loading")} />;
  if (cartError) return <ErrorState message={cartError} />;

  const allItems = cart?.items ?? [];

  if (allItems.length === 0) {
    return <p className="cart-page__empty">{t("cartEmpty")}</p>;
  }

  const items = allItems.filter((item) => selectedVariantIds.includes(item.variantId));

  if (items.length === 0) {
    return (
      <p className="cart-page__empty">
        {t.rich("nothingSelected", { link: (chunks) => <Link href="/cart">{chunks}</Link> })}
      </p>
    );
  }

  const totalAmount = items.reduce((sum, item) => sum + item.subtotal, 0);

  const effectiveSelectedAddressId =
    selectedAddressId ?? (addresses.find((address) => address.isDefault) ?? addresses[0])?.id ?? null;

  return (
    <section aria-labelledby="checkout-heading" className="checkout-page">
      <h1 id="checkout-heading">{t("title")}</h1>

      <div className="checkout-page__layout">
        <form className="checkout-form" onSubmit={handleSubmit} noValidate>
          <p className="address-picker__label">{t("address")}</p>

          <AddressBook
            mode="picker"
            addresses={addresses}
            isLoading={isLoadingAddresses}
            error={addressesError}
            onAddressesChange={refetchAddresses}
            selectedAddressId={effectiveSelectedAddressId}
            onSelectAddress={(address) => setSelectedAddressId(address.id)}
            onEditingChange={setIsEditingAddress}
          />

          <label htmlFor="checkout-note">
            {t("note")}
            <textarea
              id="checkout-note"
              value={note}
              onChange={(event) => setNote(event.target.value)}
            />
          </label>

          <label htmlFor="checkout-payment-method">
            {t("paymentMethod")}
            <select
              id="checkout-payment-method"
              value={paymentMethod}
              onChange={(event) => setPaymentMethod(event.target.value)}
            >
              {PAYMENT_METHODS.map((method) => (
                <option key={method} value={method}>
                  {labels.paymentMethod(method)}
                </option>
              ))}
            </select>
          </label>

          <button
            type="submit"
            className="btn btn--primary"
            disabled={isSubmitting || isRefreshing || cartChanged || isEditingAddress}
          >
            {isSubmitting ? t("placingOrder") : t("placeOrder")}
          </button>

          {isEditingAddress && addresses.length > 0 && (
            <p className="field-error">{t("addressFormOpen")}</p>
          )}

          {cartChanged && (
            <p role="alert" className="error-state">
              {t.rich("cartChanged", { link: (chunks) => <Link href="/cart">{chunks}</Link> })}
            </p>
          )}

          {submitError && (
            <p role="alert" className="error-state">
              {submitError}
            </p>
          )}
        </form>

        <aside className="checkout-summary" aria-label={t("summary")}>
          <h2>{t("summary")}</h2>
          <ul className="checkout-summary__items">
            {items.map((item) => (
              <li key={item.variantId}>
                {item.productImageUrl ? (
                  <ImageWithFallback
                    src={item.productImageUrl}
                    alt={item.productName}
                    className="checkout-summary__item-image"
                    placeholderClassName="checkout-summary__item-image checkout-summary__item-image--placeholder"
                  />
                ) : (
                  <div className="checkout-summary__item-image checkout-summary__item-image--placeholder" />
                )}
                <span className="checkout-summary__item-info">
                  {shop("item", {
                    name: item.productName,
                    color: labels.color(item.color),
                    size: item.size,
                    quantity: item.quantity,
                  })}
                </span>
                <span>{format.price(item.subtotal)}</span>
              </li>
            ))}
          </ul>
          <p className="checkout-summary__total">
            {t.rich("total", {
              total: format.price(totalAmount),
              strong: (chunks) => <strong>{chunks}</strong>,
            })}
          </p>
        </aside>
      </div>
    </section>
  );
}
