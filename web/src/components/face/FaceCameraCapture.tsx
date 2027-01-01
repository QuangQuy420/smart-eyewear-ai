"use client";

import { useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";
import { useCameraCapture } from "@/hooks/useCameraCapture";

interface FaceCameraCaptureProps {
  onConfirm: (file: File) => void;
  onCancel: () => void;
}

// Live mirrored camera feed -> take a photo -> review the still -> use it or retake it. All
// getUserMedia/canvas logic lives in useCameraCapture; this component only renders its status.
export function FaceCameraCapture({ onConfirm, onCancel }: FaceCameraCaptureProps) {
  const t = useTranslations("shop.camera");
  const common = useTranslations("common.actions");
  const videoRef = useRef<HTMLVideoElement>(null);
  const { status, errorMessage, start, stop, capture, retake } = useCameraCapture(videoRef);
  const [capturedUrl, setCapturedUrl] = useState<string | null>(null);
  const [captureFailed, setCaptureFailed] = useState(false);
  const capturedFileRef = useRef<File | null>(null);

  // Open the camera as soon as this component mounts (i.e. as soon as the camera is chosen).
  useEffect(() => {
    void start();
    // Intentionally run once on mount only — start()/stop() identity is not relevant here, the
    // page owns calling stop() on cancel/confirm/unmount.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Revoke the captured-still object URL once it's replaced by a new one or the component
  // unmounts — otherwise each capture leaks a blob URL.
  useEffect(() => {
    return () => {
      if (capturedUrl) URL.revokeObjectURL(capturedUrl);
    };
  }, [capturedUrl]);

  async function handleCapture() {
    setCaptureFailed(false);
    try {
      const file = await capture();
      capturedFileRef.current = file;
      setCapturedUrl(URL.createObjectURL(file));
    } catch {
      setCaptureFailed(true);
    }
  }

  function handleRetake() {
    if (capturedUrl) URL.revokeObjectURL(capturedUrl);
    setCapturedUrl(null);
    capturedFileRef.current = null;
    setCaptureFailed(false);
    // No new start()/permission prompt — the stream never stopped.
    retake();
  }

  function handleCancel() {
    stop();
    onCancel();
  }

  function handleConfirm() {
    if (!capturedFileRef.current) return;
    // Confirm-success is one of the three exit paths that must stop the stream (cancel,
    // confirm-success, unmount); the hook is owned here, so this component is the one
    // that stops it before handing the file up to the page.
    stop();
    onConfirm(capturedFileRef.current);
  }

  const isReviewing = status === "captured" && capturedUrl !== null;
  let hint: string | null = null;
  if (captureFailed) hint = t("captureFailed");
  else if (status === "idle") hint = t("starting");
  else if (status === "requesting-camera") hint = t("requesting");
  else if (status !== "streaming" && !isReviewing) hint = errorMessage;

  return (
    <div className="face-analysis__camera-frame">
      <video
        ref={videoRef}
        className="face-analysis__camera-video"
        style={isReviewing ? { display: "none" } : undefined}
        playsInline
        muted
        aria-hidden="true"
      />
      {isReviewing && (
        // eslint-disable-next-line @next/next/no-img-element -- local blob object URL from the just-captured File, not a remote/optimizable image
        <img src={capturedUrl} alt={t("capturedAlt")} className="face-analysis__camera-still" />
      )}
      <div className="face-analysis__camera-actions">
        {isReviewing ? (
          <>
            <button type="button" className="btn btn--outline btn--small" onClick={handleRetake}>
              {t("retake")}
            </button>
            <button type="button" className="btn btn--primary btn--small" onClick={handleConfirm}>
              {t("usePhoto")}
            </button>
          </>
        ) : (
          <>
            <button type="button" className="btn btn--outline btn--small" onClick={handleCancel}>
              {common("cancel")}
            </button>
            {status === "streaming" && (
              <button type="button" className="btn btn--primary btn--small" onClick={handleCapture}>
                {t("capture")}
              </button>
            )}
          </>
        )}
      </div>
      {hint && (
        <p
          role="status"
          className={`face-analysis__camera-hint${
            status === "camera-denied" || status === "unsupported" || status === "error" || captureFailed
              ? " face-analysis__camera-hint--error"
              : ""
          }`}
        >
          {hint}
        </p>
      )}
    </div>
  );
}
