"use client";

import { useEffect, useState } from "react";
import { getProducts } from "@/lib/api";
import type { FrameShape } from "@/types/product";

interface UseAvailableFrameShapesResult {
  frameShapes: FrameShape[];
}

// Only the frame shapes that appear in the catalog are offered as filters. The FrameShape enum may
// have entries that no product uses, and those would lead to an empty grid.
export function useAvailableFrameShapes(): UseAvailableFrameShapesResult {
  const [frameShapes, setFrameShapes] = useState<FrameShape[]>([]);

  useEffect(() => {
    let cancelled = false;

    async function run() {
      try {
        const response = await getProducts({ limit: 100 });
        if (cancelled) return;
        const distinct = Array.from(new Set(response.data.map((product) => product.frameShape)));
        setFrameShapes(distinct);
      } catch {
        if (!cancelled) setFrameShapes([]);
      }
    }

    void run();

    return () => {
      cancelled = true;
    };
  }, []);

  return { frameShapes };
}
