"use client";

import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { Snapshot } from "@/lib/schemas";

/** Poll /snapshots/{id} every 2 s (backing off to 8 s) until ready or failed. */
export function useSnapshot(id: string | null) {
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [error, setError] = useState<ApiError | null>(null);

  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    let delay = 2000;
    let timer: ReturnType<typeof setTimeout>;
    const tick = async () => {
      try {
        const s = await api.snapshot(id);
        if (cancelled) return;
        setSnapshot(s);
        setError(null);
        if (s.status === "ready" || s.status === "failed") return;
        delay = Math.min(8000, delay * 1.15);
      } catch (e) {
        if (cancelled) return;
        if (e instanceof ApiError && e.status === 404) {
          setError(e);
          return;
        }
        delay = Math.min(8000, delay * 2);
      }
      timer = setTimeout(tick, delay);
    };
    void tick();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [id]);

  return { snapshot, error };
}
