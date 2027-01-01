"use client";

import { useTranslations } from "next-intl";
import { useParams } from "next/navigation";
import { ErrorState } from "@/components/common/ErrorState";
import { OrderDetailPage } from "@/components/orders/OrderDetailPage";

export default function OrderDetail() {
  const t = useTranslations("shop.order");
  const params = useParams<{ id: string }>();
  const id = params.id;

  if (!id) return <ErrorState message={t("notFound")} />;

  return <OrderDetailPage id={id} />;
}
