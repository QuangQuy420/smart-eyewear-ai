"use client";

import { useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

export type CameraCaptureStatus =
  | "idle"
  | "requesting-camera"
  | "streaming"
  | "captured"
  | "camera-denied"
  | "unsupported"
  | "error";

type ErrorKey = "unsupported" | "deniedForPhoto" | "startFailed";

interface UseCameraCaptureResult {
  status: CameraCaptureStatus;
  errorMessage: string | null;
  start: () => Promise<void>;
  stop: () => void;
  capture: () => Promise<File>;
  retake: () => void;
}

// All getUserMedia + <canvas> capture logic in one place, out of the UI components. Same lifecycle
// and cleanup as useFaceTracking.ts, but simpler: no model and no per-frame loop, just opening the
// camera and grabbing a single frame on demand.
export function useCameraCapture(
  videoRef: React.RefObject<HTMLVideoElement | null>,
): UseCameraCaptureResult {
  const t = useTranslations("shop.camera");
  const [status, setStatus] = useState<CameraCaptureStatus>("idle");
  // A message key, not the text, so that an open error follows the language.
  const [errorKey, setErrorKey] = useState<ErrorKey | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  // Bumped by every start()/stop() call. A start() only applies its result if its own token is
  // still current when its async work resolves — otherwise a superseded call (e.g. React Strict
  // Mode's dev-only double-invoke of the mount effect in FaceCameraCapture.tsx, or stop() running
  // while a start() is still in flight) would overwrite streamRef with a second, untracked stream
  // that never gets stopped. Mirrors the `cancelled`-flag pattern useFaceTracking.ts uses for the
  // same race, adapted for start/stop being called imperatively rather than from one effect.
  const startTokenRef = useRef(0);

  async function start() {
    const token = ++startTokenRef.current;

    if (typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia) {
      setStatus("unsupported");
      setErrorKey("unsupported");
      return;
    }

    setStatus("requesting-camera");
    setErrorKey(null);

    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ video: true });
    } catch {
      if (token === startTokenRef.current) {
        setStatus("camera-denied");
        setErrorKey("deniedForPhoto");
      }
      return;
    }

    if (token !== startTokenRef.current) {
      // Superseded while getUserMedia was pending — don't resurrect a stream nobody wants.
      stream.getTracks().forEach((track) => track.stop());
      return;
    }

    streamRef.current = stream;
    const video = videoRef.current;
    if (!video) {
      stream.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
      setStatus("error");
      setErrorKey("startFailed");
      return;
    }

    video.srcObject = stream;
    try {
      await video.play();
    } catch {
      stream.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
      if (token === startTokenRef.current) {
        setStatus("error");
        setErrorKey("startFailed");
      }
      return;
    }

    if (token !== startTokenRef.current) {
      // Superseded while video.play() was pending — undo what we just attached.
      stream.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
      video.srcObject = null;
      return;
    }

    setStatus("streaming");
  }

  // The only thing that ends the stream — called by the page on cancel, on confirm-success, and
  // on unmount, never automatically inside capture(). Safe to call more than once.
  // Also invalidates any in-flight start() so it can't resurrect a stream after this runs.
  function stop() {
    startTokenRef.current++;
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
    const video = videoRef.current;
    if (video) video.srcObject = null;
    setStatus("idle");
    setErrorKey(null);
  }

  // Draws the current <video> frame onto an internal canvas, center-cropped to 3:4 and
  // mirrored, so the saved photo matches the mirrored live preview. Goes to "captured" but does
  // NOT stop the stream, so a retake needs no new permission prompt.
  async function capture(): Promise<File> {
    const video = videoRef.current;
    if (!video || video.videoWidth === 0 || video.videoHeight === 0) {
      throw new Error("The camera is not ready.");
    }

    const videoWidth = video.videoWidth;
    const videoHeight = video.videoHeight;

    // Center-crop the video's native frame down to a 3:4 (width:height) box before drawing —
    // a plain full-frame drawImage would distort or letterbox instead of cropping.
    const targetRatio = 3 / 4;
    let cropWidth = videoWidth;
    let cropHeight = videoHeight;
    if (videoWidth / videoHeight > targetRatio) {
      cropWidth = videoHeight * targetRatio;
    } else {
      cropHeight = videoWidth / targetRatio;
    }
    const cropX = (videoWidth - cropWidth) / 2;
    const cropY = (videoHeight - cropHeight) / 2;

    const canvas = document.createElement("canvas");
    canvas.width = cropWidth;
    canvas.height = cropHeight;
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("Cannot capture a frame from the camera.");

    // Mirror the draw (negative scale) so the captured still matches what the user saw in the
    // mirrored live preview — a CSS-only mirror on <video> does not affect what drawImage/toBlob
    // capture from that same video element.
    ctx.translate(cropWidth, 0);
    ctx.scale(-1, 1);
    ctx.drawImage(video, cropX, cropY, cropWidth, cropHeight, 0, 0, cropWidth, cropHeight);

    const blob = await new Promise<Blob | null>((resolve) => {
      canvas.toBlob(resolve, "image/jpeg", 0.92);
    });
    if (!blob) throw new Error("Cannot capture a frame from the camera.");

    setStatus("captured");
    return new File([blob], "camera-capture.jpg", { type: "image/jpeg" });
  }

  // Discards the captured still and goes back to the live feed. capture() never stopped the stream,
  // so this is only a status change.
  function retake() {
    setStatus("streaming");
  }

  // Safety net: stop the stream if the component unmounts while the camera is still running,
  // even if the page forgot to call stop() on every exit path.
  useEffect(() => {
    return () => {
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((track) => track.stop());
        streamRef.current = null;
      }
    };
  }, []);

  return { status, errorMessage: errorKey && t(errorKey), start, stop, capture, retake };
}
