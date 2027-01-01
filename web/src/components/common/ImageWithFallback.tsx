"use client";

import { useState } from "react";

interface ImageWithFallbackProps {
  src: string;
  alt: string;
  className: string;
  placeholderClassName: string;
}

// Shows the same placeholder box as "no image at all" when the image cannot be loaded, instead of
// the browser's broken-image icon.
export function ImageWithFallback({
  src,
  alt,
  className,
  placeholderClassName,
}: ImageWithFallbackProps) {
  const [errored, setErrored] = useState(false);

  if (errored) {
    return <div className={placeholderClassName} role="img" aria-label={alt} />;
  }

  return (
    // eslint-disable-next-line @next/next/no-img-element -- see ProductCard
    <img src={src} alt={alt} className={className} onError={() => setErrored(true)} />
  );
}
