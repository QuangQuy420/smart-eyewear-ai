"use client";

import { useTranslations } from "next-intl";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { useLabels } from "@/i18n/useLabels";
import { useLocalizedState } from "@/i18n/useLocalizedState";
import { useStableTranslator } from "@/i18n/useStableTranslator";
import { ApiError, deleteFaceAnalysisHistory, getFaceAnalysisHistory } from "@/lib/api";
import { ErrorState } from "@/components/common/ErrorState";
import { ImageWithFallback } from "@/components/common/ImageWithFallback";
import { LoadingState } from "@/components/common/LoadingState";
import { Pagination } from "@/components/common/Pagination";
import { useFaceAnalysis } from "@/hooks/useFaceAnalysis";
import { useStaticFaceOverlay } from "@/hooks/useStaticFaceOverlay";
import { getAccessToken } from "@/lib/auth/session";
import { track } from "@/lib/tracking/tracker";
import { pickTryOnImage } from "@/lib/productImages";
import { FaceCameraCapture } from "./FaceCameraCapture";
import { RecommendationPreview } from "./RecommendationPreview";
import type { FaceAnalysisResult, FaceMeasurements, FaceShapeProbabilities } from "@/types/face";
import type { FaceShapeTag } from "@/types/product";
import type { RecommendedProduct } from "@/types/recommendation";

const MEASUREMENT_FIELDS: (keyof FaceMeasurements)[] = [
  "face_length",
  "forehead_width",
  "cheekbone_width",
  "jaw_width",
  "length_to_width_ratio",
  "cheekbone_to_jaw_ratio",
  "forehead_to_jaw_ratio",
];

// Rough visual scale for the measurement bars only, not a calibrated metric — all 7 values are
// unitless (fractions of image dimensions, or ratios of those fractions) and land roughly in the
// 0-1.5 range in practice.
const MEASUREMENT_BAR_MAX = 1.5;

const HISTORY_PAGE_SIZE = 10;

const PHOTO_TYPES = ["image/jpeg", "image/png", "image/webp"];

// Shared between the current result and each history item — both render the same 7-field
// measurement grid from a FaceMeasurements object.
function MeasurementsGrid({ measurements }: { measurements: FaceMeasurements }) {
  const t = useTranslations("shop.face.measurement");

  return (
    <div className="face-analysis__measurements-grid">
      {MEASUREMENT_FIELDS.map((key) => {
        const value = measurements[key];
        const pct = Math.min(100, Math.round((value / MEASUREMENT_BAR_MAX) * 100));
        return (
          <div key={key}>
            <div className="face-analysis__measurement-row">
              <span className="face-analysis__measurement-label">{t(key)}</span>
              <span className="face-analysis__measurement-value">{value.toFixed(3)}</span>
            </div>
            <div className="face-analysis__measurement-bar">
              <div className="face-analysis__measurement-bar-fill" style={{ width: `${pct}%` }} />
            </div>
          </div>
        );
      })}
    </div>
  );
}

const TOP_PROBABILITIES_COUNT = 3;

// Top-3 face shapes from the ML classifier's probabilities, highest first. Bars reuse the
// measurement bar styles; probabilities are already 0-1, so no scale constant is needed.
function TopProbabilities({ probabilities }: { probabilities: FaceShapeProbabilities }) {
  const labels = useLabels();
  const top = (Object.entries(probabilities) as [FaceShapeTag, number][])
    .sort(([, a], [, b]) => b - a)
    .slice(0, TOP_PROBABILITIES_COUNT);

  return (
    <div className="face-analysis__probabilities">
      {top.map(([shape, probability]) => {
        const pct = Math.round(probability * 100);
        return (
          <div key={shape} className="face-analysis__prob-row">
            <div className="face-analysis__measurement-row">
              <span className="face-analysis__measurement-label">{labels.faceShape(shape)}</span>
              <span className="face-analysis__measurement-value">{pct}%</span>
            </div>
            <div className="face-analysis__measurement-bar">
              <div className="face-analysis__measurement-bar-fill" style={{ width: `${pct}%` }} />
            </div>
          </div>
        );
      })}
    </div>
  );
}

// Uploads a face photo (previewed locally while the request is in flight), then shows the
// shape/confidence + measurements on success.
export function FaceAnalysisPage() {
  const t = useTranslations("shop.face");
  const common = useTranslations("common.actions");
  const detection = useTranslations("shop.faceDetection");
  const stableT = useStableTranslator();
  const labels = useLabels();
  const router = useRouter();
  const { result, isLoading, error, analyze, clearError } = useFaceAnalysis();
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  // The camera gives no file name, so its photo is shown with a fixed label.
  const [photo, setPhoto] = useState<{ source: "file"; name: string } | { source: "camera" } | null>(
    null,
  );

  // Which of the two ways to give a photo is active — "camera" swaps the preview box for the
  // live camera capture flow and hides the file input so the two can't be triggered at once.
  const [photoSource, setPhotoSource] = useState<"idle" | "camera">("idle");
  const canChoosePhoto = photoSource === "idle" && !isLoading;

  const [isDragging, setIsDragging] = useState(false);
  const [dropError, setDropError] = useLocalizedState<string | null>(null);

  // Gate: only a logged-in user may upload/analyze a photo. Checked on mount, same as
  // AdminGuard — the underlying gateway route also enforces this (401), this is just the UI gate.
  const [authChecked, setAuthChecked] = useState(false);
  const [isAuthenticated, setIsAuthenticated] = useState(false);

  const [history, setHistory] = useState<FaceAnalysisResult[]>([]);
  // History is one section of this page (not the page's main list), so its page number lives in
  // local state rather than the URL.
  const [historyPage, setHistoryPage] = useState(1);
  // Bumped to refetch the current history page (after a new analysis or a delete).
  const [historyReloadKey, setHistoryReloadKey] = useState(0);
  const [historyTotalPages, setHistoryTotalPages] = useState(1);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  // Separate from `historyError` on purpose: `historyError` gates whether the whole history
  // list renders at all (see the JSX below), so a failed delete must not reuse it — that would
  // hide every other item's buttons behind one error message.
  const [deleteError, setDeleteError] = useLocalizedState<string | null>(null);

  // A clicked history item becomes the page's single active result. It takes precedence
  // over `result` until either another history item is clicked or a fresh upload succeeds.
  const [selectedHistoryItem, setSelectedHistoryItem] = useState<FaceAnalysisResult | null>(null);

  // A fresh analyze() success must take back over as the active result. Adjusted during
  // render (not a useEffect — react-hooks/set-state-in-effect) by tracking the previous `result`
  // in state (not a ref — react-hooks/refs forbids reading/writing a ref during render, same
  // reasoning TryOnPage.tsx's `hasShownCamera` comment documents), so it clears in the same
  // render `result` changes in, with no extra render pass.
  const [previousResult, setPreviousResult] = useState(result);
  if (result !== previousResult) {
    setPreviousResult(result);
    if (result) {
      setSelectedHistoryItem(null);
      // The new analysis is the newest history entry: show the first page, refreshed.
      setHistoryPage(1);
      setHistoryReloadKey((key) => key + 1);
    }
  }

  const activeResult = selectedHistoryItem ?? result;

  // Static-photo try-on: which recommended frame (if any) is being tried on the local
  // preview photo. Only a fresh result has that photo — the server never stores it, so a history
  // item has none. Reset whenever the active result changes, so switching never leaves a stale
  // overlay drawn from a previous photo's landmarks. Same render-time-adjustment pattern as
  // above.
  const [selectedFrame, setSelectedFrame] = useState<RecommendedProduct | null>(null);
  const [previousActiveResult, setPreviousActiveResult] = useState(activeResult);
  if (activeResult !== previousActiveResult) {
    setPreviousActiveResult(activeResult);
    if (selectedFrame) setSelectedFrame(null);
  }

  const overlayCanvasRef = useRef<HTMLCanvasElement>(null);
  const overlayThumbnail = selectedFrame ? pickTryOnImage(selectedFrame) : null;
  const { status: overlayStatus, errorMessage: overlayErrorMessage } = useStaticFaceOverlay({
    photoUrl: selectedFrame && !selectedHistoryItem ? previewUrl : null,
    overlayImageUrl: overlayThumbnail?.imageUrl ?? null,
    canvasRef: overlayCanvasRef,
  });

  useEffect(() => {
    async function verifyLoggedIn() {
      const token = getAccessToken();
      if (!token) {
        router.replace("/login");
        setIsAuthenticated(false);
        setAuthChecked(true);
        return;
      }
      setIsAuthenticated(true);
      setAuthChecked(true);
    }
    void verifyLoggedIn();
  }, [router]);

  useEffect(() => {
    const token = getAccessToken();
    if (!token) return;

    let cancelled = false;
    async function loadHistory() {
      setHistoryLoading(true);
      setHistoryError(null);
      try {
        const result = await getFaceAnalysisHistory(token as string, {
          page: historyPage,
          limit: HISTORY_PAGE_SIZE,
        });
        if (!cancelled) {
          setHistory(result.data);
          setHistoryTotalPages(result.meta.totalPages);
        }
      } catch (err) {
        if (!cancelled) {
          setHistoryError(err instanceof ApiError ? err.message : stableT("shop.face.historyFailed"));
        }
      } finally {
        if (!cancelled) setHistoryLoading(false);
      }
    }
    void loadHistory();
    return () => {
      cancelled = true;
    };
  }, [historyPage, historyReloadKey, stableT]);

  // Revoke the local object URL once it's no longer the active preview (either replaced by a
  // new selection, or the component unmounts) — otherwise each upload leaks a blob URL.
  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  async function handleFileChange(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (file) await selectFile(file);
  }

  // Always cancels the event: the browser would otherwise leave the page to open the dropped file.
  function handleDragOver(event: React.DragEvent) {
    event.preventDefault();
    if (canChoosePhoto) setIsDragging(true);
    else event.dataTransfer.dropEffect = "none";
  }

  function handleDragLeave(event: React.DragEvent) {
    // Also fires when the pointer moves onto a child of the card.
    if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setIsDragging(false);
  }

  async function handleDrop(event: React.DragEvent) {
    event.preventDefault();
    setIsDragging(false);
    const file = event.dataTransfer.files[0];
    if (!file || !canChoosePhoto) return;
    // The file dialog filters by type, a drop does not.
    if (!PHOTO_TYPES.includes(file.type)) {
      clearError();
      setDropError(t("dropTypeInvalid"));
      return;
    }
    await selectFile(file);
  }

  async function selectFile(file: File) {
    setDropError(null);
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setPreviewUrl(URL.createObjectURL(file));
    setPhoto({ source: "file", name: file.name });
    // A new upload replaces any history item being viewed.
    setSelectedHistoryItem(null);
    await analyze(file);
  }

  // photoSource goes back to "idle" together with the new previewUrl, so the preview box shows the
  // captured photo at once, as it does for an uploaded file.
  async function handleCameraConfirm(file: File) {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setPreviewUrl(URL.createObjectURL(file));
    setPhoto({ source: "camera" });
    setPhotoSource("idle");
    setSelectedHistoryItem(null);
    await analyze(file);
  }

  function handleCameraCancel() {
    setPhotoSource("idle");
  }

  // Deletes one history item. Confirms first, then removes it from `history` on success and
  // clears `selectedHistoryItem` if that item was the one being previewed.
  async function handleDeleteHistoryItem(id: string) {
    if (!window.confirm(t("confirmDelete"))) return;

    const token = getAccessToken();
    if (!token) return;

    setDeletingId(id);
    setDeleteError(null);
    try {
      await deleteFaceAnalysisHistory(id, token);
      setHistory((prev) => prev.filter((item) => item.id !== id));
      setSelectedHistoryItem((prev) => (prev?.id === id ? null : prev));
      // The last item of a later page is gone: go back one page; otherwise reload this
      // page so the next item moves up into it.
      if (history.length === 1 && historyPage > 1) setHistoryPage(historyPage - 1);
      else setHistoryReloadKey((key) => key + 1);
    } catch (err) {
      setDeleteError(err instanceof ApiError ? err.message : t("deleteFailed"));
    } finally {
      setDeletingId(null);
    }
  }

  // The photo is never stored on the server, so only the local preview can be shown — and only
  // for the fresh result it belongs to. A selected history item shows no photo.
  const displayImageUrl = selectedHistoryItem ? null : previewUrl;
  const confidencePct = activeResult ? Math.round(activeResult.confidence * 100) : null;
  const isLowConfidence = confidencePct !== null && confidencePct < 70;

  // Whether the top photo+recommendations row is showing — mirrors the condition that row is
  // gated on below. When true, the upload card moves into that row's left column (instead of
  // rendering full-width above everything) so the recommendations column sits beside the photo
  // itself, not below the shape/confidence/measurements info (which renders full-width below).
  const showResultLayout = !isLoading && !error && Boolean(activeResult);

  // Matches the recommend column's card height to the photo column's rendered height, so their
  // bottom edges line up — a plain CSS grid row can't do this on its own (an "auto" row sizes to
  // each column's max-content regardless of overflow/min-height tricks on the taller column, so
  // it never actually shrinks the recommend column to match a shorter photo column; verified by
  // measuring the real rendered boxes rather than assuming the CSS trick worked). Only applied at
  // the >900px breakpoint where the two columns actually share a row (see globals.css) — below
  // that they stack, so the list should just grow naturally instead of being height-capped.
  const photoColumnRef = useRef<HTMLDivElement>(null);
  const recommendCardRef = useRef<HTMLDivElement>(null);
  const [recommendMaxHeight, setRecommendMaxHeight] = useState<number | null>(null);

  useEffect(() => {
    const photoColumn = photoColumnRef.current;
    if (!photoColumn) return;

    const mediaQuery = window.matchMedia("(min-width: 901px)");

    function updateHeight() {
      // Non-null: this closure is only ever created/called after the `!photoColumn` early
      // return above, and `photoColumn` is a const, so it can't become null afterward.
      setRecommendMaxHeight(mediaQuery.matches ? photoColumn!.getBoundingClientRect().height : null);
    }

    const resizeObserver = new ResizeObserver(updateHeight);
    resizeObserver.observe(photoColumn);
    mediaQuery.addEventListener("change", updateHeight);
    updateHeight();

    return () => {
      resizeObserver.disconnect();
      mediaQuery.removeEventListener("change", updateHeight);
    };
  }, [showResultLayout]);

  // Not logged in — don't render the upload UI at all. We already redirect above; this
  // covers the render before the redirect takes effect and the (unreachable in practice, but
  // safe) case where redirect is blocked.
  if (authChecked && !isAuthenticated) {
    return (
      <section aria-labelledby="face-analysis-heading" className="face-analysis">
        <h1 id="face-analysis-heading" className="face-analysis__title">
          {t("title")}
        </h1>
        <p className="face-analysis__subtitle">
          {t.rich("logInHint", { link: (chunks) => <Link href="/login">{chunks}</Link> })}
        </p>
      </section>
    );
  }

  // Extracted so it can render either full-width above the results (no result yet, loading, or
  // error) or as the first item in the left column once the two-column result layout is showing
  // (showResultLayout) — the recommendations column must sit beside this card, not beside the
  // measurements list below it.
  const uploadCard = (
    <div
      className={`face-analysis__card${isDragging ? " face-analysis__card--dragging" : ""}`}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
    >
      <p className="face-analysis__section-label">{t("choosePhoto")}</p>
      <div className="face-analysis__upload-row">
        <label className="face-analysis__file-button">
          {t("chooseFile")}
          <input
            type="file"
            accept={PHOTO_TYPES.join(",")}
            disabled={!canChoosePhoto}
            onChange={handleFileChange}
            aria-label={t("uploadLabel")}
          />
        </label>
        <button
          type="button"
          className="face-analysis__camera-button"
          disabled={!canChoosePhoto}
          onClick={() => {
            setDropError(null);
            setPhotoSource("camera");
          }}
        >
          {t("takePhoto")}
        </button>
        <span className="face-analysis__file-name">
          {photo?.source === "camera" ? t("cameraFile") : (photo?.name ?? t("noFile"))}
        </span>
      </div>
      {dropError && <ErrorState message={dropError} />}
      <div className="face-analysis__preview-frame">
        {photoSource === "camera" ? (
          <FaceCameraCapture onConfirm={handleCameraConfirm} onCancel={handleCameraCancel} />
        ) : (
          <div className="face-analysis__preview-box">
            {selectedFrame ? (
              <canvas ref={overlayCanvasRef} className="face-analysis__preview-image" />
            ) : displayImageUrl ? (
              <ImageWithFallback
                src={displayImageUrl}
                alt={t("photoAlt")}
                className="face-analysis__preview-image"
                placeholderClassName="face-analysis__preview-image face-analysis__preview-placeholder"
              />
            ) : (
              <p className="face-analysis__preview-placeholder">
                {t(selectedHistoryItem ? "noPhotoInHistory" : "dropHint")}
              </p>
            )}
          </div>
        )}
      </div>
      {selectedFrame && (
        <div className="face-analysis__tryon-bar">
          {overlayStatus !== "ready" && (
            <p role="status" className="face-analysis__tryon-hint">
              {overlayStatus === "loading-model" && detection("loadingModel")}
              {overlayStatus === "detecting" && detection("detectingInPhoto")}
              {overlayErrorMessage}
            </p>
          )}
          <button
            type="button"
            className="btn btn--outline btn--small"
            onClick={() => setSelectedFrame(null)}
          >
            {t("viewOriginal")}
          </button>
        </div>
      )}
      <p className="face-analysis__privacy-note">
        <svg
          width="15"
          height="15"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          aria-hidden="true"
        >
          <path d="M12 2l8 4v6c0 5-3.4 8.5-8 10-4.6-1.5-8-5-8-10V6l8-4z" />
        </svg>
        {t("privacyNote")}
      </p>
    </div>
  );

  return (
    <section aria-labelledby="face-analysis-heading" className="face-analysis">
      <p className="face-analysis__eyebrow">{t("eyebrow")}</p>
      <h1 id="face-analysis-heading" className="face-analysis__title">
        {t("title")}
      </h1>
      <p className="face-analysis__subtitle">{t("subtitle")}</p>

      {!showResultLayout && uploadCard}

      {isLoading && <LoadingState label={t("analyzing")} />}
      {!isLoading && error && <ErrorState message={error} />}

      {!isLoading && !error && activeResult && (
        <>
          {/* Top: photo + recommendations side by side, so trying on a suggestion needs no
              scrolling. Shape/confidence + measurements move below, full-width, since they're
              read-once info rather than something to click while looking at the photo. */}
          <div className="face-analysis__result-layout">
            <div className="face-analysis__result-column" ref={photoColumnRef}>
              {uploadCard}
            </div>

            <div className="face-analysis__recommend-column">
              <div
                className="face-analysis__card"
                ref={recommendCardRef}
                style={{ maxHeight: recommendMaxHeight ?? undefined }}
              >
                <p className="face-analysis__section-label">{t("recommended")}</p>
                <RecommendationPreview
                  faceShape={activeResult.faceShape}
                  // A history item has no photo to try frames on — hide that button for it.
                  onTryOnPhoto={
                    selectedHistoryItem
                      ? undefined
                      : (frame) => {
                          setSelectedFrame(frame);
                          // A photo try-on counts as a TRY_ON for the analysed face shape.
                          track("TRY_ON", frame.id, { faceShape: activeResult.faceShape });
                        }
                  }
                />
              </div>
            </div>
          </div>

          <div className="face-analysis__card face-analysis__result-card">
            <div className="face-analysis__result-icon" aria-hidden="true">
              <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#F7F3EC" strokeWidth="1.6">
                <ellipse cx="12" cy="12" rx="6.5" ry="9" />
              </svg>
            </div>
            <div className="face-analysis__result-shape">
              <p className="face-analysis__result-label">{t("shape")}</p>
              <p className="face-analysis__result-value">{labels.faceShape(activeResult.faceShape)}</p>
              {/* Older history rows have no method — show no badge for them. */}
              {activeResult.method === "ml" && (
                <span className="face-analysis__method-badge">
                  {activeResult.modelVersion ? `ML · ${activeResult.modelVersion}` : "ML"}
                </span>
              )}
              {activeResult.method === "rule" && (
                <span className="face-analysis__method-badge">{t("ruleMethod")}</span>
              )}
            </div>
            <div className="face-analysis__result-confidence">
              <p className="face-analysis__result-label">{t("confidence")}</p>
              <p
                className={`face-analysis__confidence-value ${
                  isLowConfidence
                    ? "face-analysis__confidence-value--low"
                    : "face-analysis__confidence-value--high"
                }`}
              >
                {confidencePct}%
              </p>
            </div>
          </div>

          {isLowConfidence && (
            <div className="face-analysis__hint">
              <svg
                width="15"
                height="15"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                aria-hidden="true"
              >
                <path d="M12 9v4M12 17h.01" />
                <circle cx="12" cy="12" r="9" />
              </svg>
              <span>{t("lowConfidence")}</span>
            </div>
          )}

          {activeResult.method === "ml" && activeResult.probabilities && (
            <div className="face-analysis__card">
              <p className="face-analysis__section-label">{t("topShapes")}</p>
              <TopProbabilities probabilities={activeResult.probabilities} />
            </div>
          )}

          <div className="face-analysis__card">
            <p className="face-analysis__section-label">{t("measurements")}</p>
            <MeasurementsGrid measurements={activeResult.measurements} />
          </div>
        </>
      )}

      <div className="face-analysis__card">
        <p className="face-analysis__section-label">{t("history")}</p>
        {historyLoading && <LoadingState label={t("historyLoading")} />}
        {!historyLoading && historyError && <ErrorState message={historyError} />}
        {!historyLoading && !historyError && deleteError && <ErrorState message={deleteError} />}
        {!historyLoading && !historyError && history.length === 0 && (
          <p className="face-analysis__preview-placeholder">
            {t("historyEmpty")}
          </p>
        )}
        {!historyLoading && !historyError && history.length > 0 && (
          <div className="face-analysis__history-list">
            {history.map((item) => (
              <div key={item.id} className="face-analysis__history-item">
                <div className="face-analysis__history-top">
                  <div className="face-analysis__history-thumb" aria-hidden="true">
                    <svg
                      width="26"
                      height="26"
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="1.6"
                    >
                      <ellipse cx="12" cy="12" rx="6.5" ry="9" />
                    </svg>
                  </div>
                  <div className="face-analysis__history-details">
                    <div>
                      <p className="face-analysis__result-label">{t("shape")}</p>
                      <p className="face-analysis__history-value">{labels.faceShape(item.faceShape)}</p>
                    </div>
                    <div>
                      <p className="face-analysis__result-label">{t("confidence")}</p>
                      <p className="face-analysis__history-value">{Math.round(item.confidence * 100)}%</p>
                    </div>
                  </div>
                  <button
                    type="button"
                    className="btn btn--outline btn--small"
                    onClick={() => {
                      // A failed analysis must not hide the history item being opened.
                      clearError();
                      setSelectedHistoryItem(item);
                    }}
                  >
                    {t("viewAgain")}
                  </button>
                  <button
                    type="button"
                    className="btn btn--outline btn--small"
                    onClick={() => handleDeleteHistoryItem(item.id)}
                    disabled={deletingId === item.id}
                  >
                    {common(deletingId === item.id ? "deleting" : "delete")}
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
        {!historyLoading && !historyError && (
          <Pagination
            page={historyPage}
            totalPages={historyTotalPages}
            onPageChange={setHistoryPage}
          />
        )}
      </div>
    </section>
  );
}
