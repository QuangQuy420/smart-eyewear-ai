import type { useTranslations } from "next-intl";

export type AdminTranslator = ReturnType<typeof useTranslations<"admin">>;

// Label of a value that comes from an API (`admin.<group>.<value>`). An unknown value is shown as
// it is, or as `fallback`.
export function labelOr(
  t: AdminTranslator,
  group: string,
  value: string,
  fallback: string = value,
): string {
  const key = `${group}.${value}` as Parameters<typeof t.has>[0];
  return t.has(key) ? t(key as never) : fallback;
}
