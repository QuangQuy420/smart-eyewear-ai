import type {
  FaceShapeTag,
  FrameShape,
  GenderTarget,
  MaterialType,
  ProductSort,
} from "@/types/product";
import type { OrderStatus } from "@/types/order";

// Fixed display orders for selects and tag pickers. The labels are in messages/<locale>/labels.json
// (see useLabels).
export const FACE_SHAPE_TAGS: FaceShapeTag[] = [
  "OVAL",
  "ROUND",
  "SQUARE",
  "HEART",
  "DIAMOND",
  "OBLONG",
];

export const FRAME_SHAPES: FrameShape[] = [
  "ROUND",
  "SQUARE",
  "RECTANGLE",
  "AVIATOR",
  "CAT_EYE",
  "OVAL",
  "WAYFARER",
  "RIMLESS",
];

export const GENDER_TARGETS: GenderTarget[] = ["UNISEX", "MALE", "FEMALE"];

export const MATERIAL_TYPES: MaterialType[] = [
  "ACETATE",
  "METAL",
  "TITANIUM",
  "TR90",
  "PLASTIC",
  "MIXED",
];

export const PRODUCT_SORTS: ProductSort[] = ["newest", "price_asc", "price_desc", "rating"];

// The methods payment-service supports, in the order the checkout page offers them.
export const PAYMENT_METHODS = ["CARD", "SEPAY"] as const;

export const ORDER_STATUSES: OrderStatus[] = [
  "PENDING",
  "AWAITING_PAYMENT",
  "CONFIRMED",
  "PROCESSING",
  "SHIPPING",
  "DELIVERED",
  "COMPLETED",
  "CANCELLED",
];
