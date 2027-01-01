// Same fields as order-service's saga log responses; api-gateway passes them through unchanged.

export type SagaLogStage =
  | "CREATED"
  | "STOCK_RESERVE_REQUESTED"
  | "STOCK_RESERVED"
  | "STOCK_RESERVE_REJECTED"
  | "PAYMENT_CREATE_REQUESTED"
  | "PAYMENT_COMPLETED"
  | "PAYMENT_FAILED"
  | "STOCK_RELEASE_REQUESTED"
  | "PAYMENT_REFUND_REQUESTED"
  | "PAYMENT_REFUNDED"
  | "STOCK_RESTOCK_REQUESTED"
  | "RECONCILIATION_RESENT"
  | "RECONCILIATION_EXHAUSTED"
  | "DEAD_LETTERED"
  | "OUTBOX_FAILED";

export type SagaLogLevel = "INFO" | "WARN";

// The service an entry's event was sent from (sourceService) or to (targetService).
export type SagaLogService =
  | "ORDER_SERVICE"
  | "PRODUCT_SERVICE"
  | "PAYMENT_SERVICE"
  | "MESSAGE_BROKER";

// One row per calendar day (Asia/Ho_Chi_Minh) that has at least one saga-log entry. `date` is an ISO date string ("yyyy-MM-dd").
export interface SagaLogDay {
  date: string;
  totalCount: number;
  hasWarning: boolean;
}

// One row per order with saga-log activity on a selected day.
export interface OrderLogSummary {
  orderId: string;
  orderCode: string;
  entryCount: number;
  worstLevel: SagaLogLevel;
  lastOccurredAt: string;
}

// A single entry in one order's full saga timeline (not limited to the selected day).
export interface OrderSagaLog {
  stage: SagaLogStage;
  level: SagaLogLevel;
  message: string;
  sourceService: SagaLogService;
  targetService: SagaLogService | null;
  errorDetail: string | null;
  retryCount: number | null;
  occurredAt: string;
}
