// Same fields as order-service's cart responses and requests.

// Why an item can't be checked out right now.
export type CartUnavailableReason =
  | "PRODUCT_UNAVAILABLE"
  | "VARIANT_REMOVED"
  | "OUT_OF_STOCK"
  | "INSUFFICIENT_STOCK";

export interface CartItem {
  productId: string;
  variantId: string;
  productName: string;
  skuVariant: string;
  color: string;
  colorHex: string | null;
  size: string;
  productImageUrl: string | null;
  basePrice: number;
  extraPrice: number;
  unitPrice: number;
  quantity: number;
  subtotal: number;
  // Kept in sync with product-service by order-service; an unavailable item stays in the cart
  // but can't be selected for checkout.
  available: boolean;
  unavailableReason: CartUnavailableReason | null;
  availableStock: number | null;
}

export interface Cart {
  userId: string;
  items: CartItem[];
  totalQuantity: number;
  totalAmount: number;
  createdAt: string;
  updatedAt: string;
}

// POST /cart/refresh: the re-synced cart plus the variants whose price or availability changed.
export interface CartRefreshResult {
  cart: Cart;
  changedVariantIds: string[];
}

export interface AddCartItemPayload {
  productId: string;
  variantId: string;
  quantity: number;
}

export interface UpdateCartItemPayload {
  quantity: number;
}
