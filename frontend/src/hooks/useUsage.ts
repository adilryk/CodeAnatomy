"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { Usage } from "@/lib/schemas";

export function useUsage() {
  const [usage, setUsage] = useState<Usage | null>(null);
  const refresh = useCallback(async () => {
    try {
      setUsage(await api.usage());
    } catch {
      /* the meter is informational */
    }
  }, []);
  useEffect(() => {
    void refresh();
    const t = setInterval(() => void refresh(), 60_000);
    return () => clearInterval(t);
  }, [refresh]);
  const update = useCallback((used: number, budget: number) => {
    setUsage((u) => (u ? { ...u, used, budget, remaining: Math.max(0, budget - used) } : u));
  }, []);
  return { usage, refresh, update };
}
