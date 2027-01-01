"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";
import { ApiError, getFaceShapeModelFile, getPreferenceModelFile } from "@/lib/api";
import { getAccessToken } from "@/lib/auth/session";
import { useLabels } from "@/i18n/useLabels";
import type { AiModelKind } from "@/types/admin-analytics";

interface ModelReportImageProps {
  model: AiModelKind;
  version: string;
  name: string;
}

// One report PNG of a model version. The file
// comes as base64 inside the JSON envelope (a plain <img src> to the gateway could not send the
// bearer token), one request per image, and is shown as a data: URL.
export function ModelReportImage({ model, version, name }: ModelReportImageProps) {
  const t = useTranslations("admin");
  const labels = useLabels();
  const [src, setSrc] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const title = labels.modelReportImage(name);

  useEffect(() => {
    let cancelled = false;

    async function run() {
      const token = getAccessToken();
      if (!token) {
        if (!cancelled) {
          setError(t("common.loginRequired"));
          setIsLoading(false);
        }
        return;
      }

      setIsLoading(true);
      setError(null);
      try {
        const fetchFile = model === "face-shape" ? getFaceShapeModelFile : getPreferenceModelFile;
        const file = await fetchFile(token, version, name);
        if (!cancelled) setSrc(`data:${file.contentType || "image/png"};base64,${file.dataBase64}`);
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof ApiError ? err.message : t("aiModelDetail.image.loadFailed"));
        }
      } finally {
        if (!cancelled) setIsLoading(false);
      }
    }

    void run();

    return () => {
      cancelled = true;
    };
  }, [model, version, name, t]);

  return (
    // Confusion-matrix PNGs hold two matrices side by side, so they take a full grid row.
    <figure
      className={`admin-model-report__figure${
        name.startsWith("confusion_") ? " admin-model-report__figure--wide" : ""
      }`}
    >
      <figcaption className="admin-model-report__caption">{title}</figcaption>
      {/* After a language change the PNG loads again; keep showing the one already there. */}
      {isLoading && !src && (
        <div className="admin-model-report__placeholder">{t("aiModelDetail.image.loading")}</div>
      )}
      {!isLoading && error && (
        <div
          className="admin-model-report__placeholder admin-model-report__placeholder--error"
          role="alert"
        >
          {error}
        </div>
      )}
      {!error && src && (
        // eslint-disable-next-line @next/next/no-img-element -- base64 data: URL fetched through the authenticated API, not an optimizable remote image
        <img className="admin-model-report__image" src={src} alt={title} />
      )}
      <span className="admin-model-report__file">{name}</span>
    </figure>
  );
}
