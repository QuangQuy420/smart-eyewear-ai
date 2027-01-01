// Same fields as order-service's responses and requests; api-gateway passes them through unchanged.

export type OrderStatus =
  | "PENDING"
  | "AWAITING_PAYMENT"
  | "CONFIRMED"
  | "PROCESSING"
  | "SHIPPING"
  | "DELIVERED"
  | "COMPLETED"
  | "CANCELLED";

export type PaymentStatus = "UNPAID" | "PENDING" | "PAID" | "FAILED" | "CANCELLED" | "REFUNDED";

export interface OrderItem {
  id: string;
  productId: string;
  variantId: string;
  productName: string;
  skuVariant: string;
  color: string;
  colorHex: string | null;
  size: string;
  productImageUrl: string | null;
  unitPrice: number;
  quantity: number;
  subtotal: number;
}

export interface OrderStatusHistoryEntry {
  id: string;
  status: OrderStatus;
  changedBy: string | null;
  note: string | null;
  changedAt: string;
}

// A row of the paginated order list.
export interface OrderSummary {
  id: string;
  orderCode: string;
  totalAmount: number;
  status: OrderStatus;
  paymentMethod: string;
  paymentStatus: PaymentStatus;
  receiverName: string;
  receiverPhone: string;
  createdAt: string;
}

// Order detail.
export interface Order {
  id: string;
  orderCode: string;
  userId: string;
  totalAmount: number;
  status: OrderStatus;
  paymentId: string | null;
  paymentMethod: string;
  paymentStatus: PaymentStatus;
  // Bank transfers only (UTC, with Z): the order is cancelled when no money arrives by then.
  paymentDeadline: string | null;
  receiverName: string;
  receiverPhone: string;
  shippingAddress: string;
  note: string | null;
  items: OrderItem[];
  statusHistories: OrderStatusHistoryEntry[];
  createdAt: string;
  updatedAt: string;
}

// `variantIds` is the part of the cart the user picked to check out: order-service creates the order
// from just these and leaves the rest of the cart untouched.
export interface CheckoutPayload {
  receiverName: string;
  receiverPhone: string;
  shippingAddress: string;
  note?: string;
  paymentMethod: string;
  variantIds: string[];
  // variantId → unit price the user saw on the checkout page. order-service compares the live
  // price against it and answers 409 CART_CHANGED on a mismatch.
  expectedUnitPrices?: Record<string, number>;
}

export interface CheckoutResult {
  orderId: string;
  orderCode: string;
  totalAmount: number;
  orderStatus: OrderStatus;
  paymentId: string;
  paymentStatus: PaymentStatus;
  paymentUrl: string | null;
}

// What the customer needs to pay by bank transfer.
export interface TransferInfo {
  amount: number;
  receivedAmount: number;
  remainingAmount: number;
  bank: string;
  accountNumber: string;
  accountHolder: string | null;
  transferContent: string;
  qrUrl: string;
}

export interface CancelOrderPayload {
  reason: string;
}

// Query params of the order list (`page` is 1-based).
export interface GetOrdersParams {
  status?: OrderStatus;
  page?: number;
  limit?: number;
}

// The admin dashboard's order totals. `ordersByStatus` only contains statuses that have at least one
// order.
export interface AdminOrdersSummary {
  totalOrders: number;
  ordersByStatus: Partial<Record<OrderStatus, number>>;
}
