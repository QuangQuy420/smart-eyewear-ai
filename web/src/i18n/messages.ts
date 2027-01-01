import type { Locale } from "./config";
import enAdmin from "../../messages/en/admin.json";
import enCommon from "../../messages/en/common.json";
import enLabels from "../../messages/en/labels.json";
import enShop from "../../messages/en/shop.json";
import viAdmin from "../../messages/vi/admin.json";
import viCommon from "../../messages/vi/common.json";
import viLabels from "../../messages/vi/labels.json";
import viShop from "../../messages/vi/shop.json";

// One top-level namespace per file. English is the source of the message types.
const en = { common: enCommon, labels: enLabels, shop: enShop, admin: enAdmin };
export type Messages = typeof en;

const vi: Messages = { common: viCommon, labels: viLabels, shop: viShop, admin: viAdmin };

export const MESSAGES: Record<Locale, Messages> = { en, vi };
