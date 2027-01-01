"use client";

import { useTranslations } from "next-intl";
import { useParams } from "next/navigation";
import { ErrorState } from "@/components/common/ErrorState";
import { AiModelDetailPage } from "@/components/admin/AiModelDetailPage";
import type { AiModelKind } from "@/types/admin-analytics";

const MODEL_KINDS: AiModelKind[] = ["face-shape", "preference"];

export default function AdminAiModelVersionDetail() {
  const t = useTranslations("admin");
  const params = useParams<{ model: string; version: string }>();
  const model = MODEL_KINDS.find((kind) => kind === params.model);
  const version = params.version;

  if (!model || !version) return <ErrorState message={t("aiModelDetail.notFound")} />;

  return <AiModelDetailPage model={model} version={version} />;
}
