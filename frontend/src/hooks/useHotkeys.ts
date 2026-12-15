"use client";

import { useEffect } from "react";

type Handler = (e: KeyboardEvent) => void;

/** Keys like "mod+k", "alt+1", "escape". `mod` = Ctrl on Windows/Linux, Cmd on macOS. */
export function useHotkeys(map: Record<string, Handler>) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      for (const [combo, fn] of Object.entries(map)) {
        const parts = combo.toLowerCase().split("+");
        const key = parts[parts.length - 1];
        const mod = parts.includes("mod");
        const alt = parts.includes("alt");
        if (mod && !(e.ctrlKey || e.metaKey)) continue;
        if (alt && !e.altKey) continue;
        if (!mod && !alt && (e.ctrlKey || e.metaKey || e.altKey)) continue;
        const pressed = alt && /^\d$/.test(key ?? "") ? e.code === `Digit${key}` : e.key.toLowerCase() === key;
        if (pressed) {
          e.preventDefault();
          fn(e);
          return;
        }
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [map]);
}
