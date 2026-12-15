"use client";

import { create } from "zustand";
import type { CitationRef } from "./citations";

export type Level = "beginner" | "viva";
export type MobileTab = "chat" | "code" | "files";

interface WorkspaceState {
  openFiles: string[];
  activeFile: string | null;
  highlight: CitationRef | null;
  level: Level;
  mobileTab: MobileTab;
  pendingQuestion: string | null;
  openCitation: (c: CitationRef) => void;
  openFile: (path: string) => void;
  closeFile: (path: string) => void;
  setLevel: (l: Level) => void;
  setMobileTab: (t: MobileTab) => void;
  ask: (q: string) => void;
  consumeQuestion: () => string | null;
  reset: () => void;
}

export const useWorkspace = create<WorkspaceState>((set, get) => ({
  openFiles: [],
  activeFile: null,
  highlight: null,
  level: "beginner",
  mobileTab: "chat",
  pendingQuestion: null,
  openCitation: (c) =>
    set((s) => ({
      openFiles: s.openFiles.includes(c.path) ? s.openFiles : [...s.openFiles, c.path].slice(-8),
      activeFile: c.path,
      highlight: c,
      mobileTab: "code",
    })),
  openFile: (path) =>
    set((s) => ({
      openFiles: s.openFiles.includes(path) ? s.openFiles : [...s.openFiles, path].slice(-8),
      activeFile: path,
      highlight: s.highlight?.path === path ? s.highlight : null,
    })),
  closeFile: (path) =>
    set((s) => {
      const openFiles = s.openFiles.filter((p) => p !== path);
      const activeFile = s.activeFile === path ? (openFiles[openFiles.length - 1] ?? null) : s.activeFile;
      return { openFiles, activeFile, highlight: s.highlight?.path === path ? null : s.highlight };
    }),
  setLevel: (level) => set({ level }),
  setMobileTab: (mobileTab) => set({ mobileTab }),
  ask: (q) => set({ pendingQuestion: q, mobileTab: "chat" }),
  consumeQuestion: () => {
    const q = get().pendingQuestion;
    if (q) set({ pendingQuestion: null });
    return q;
  },
  reset: () => set({ openFiles: [], activeFile: null, highlight: null, pendingQuestion: null }),
}));

// BYOK: kept in memory only (never persisted, never sent anywhere but our API proxy).
interface KeyState {
  apiKey: string;
  model: string;
  setKey: (apiKey: string, model: string) => void;
  clear: () => void;
}

export const useApiKey = create<KeyState>((set) => ({
  apiKey: "",
  model: "",
  setKey: (apiKey, model) => set({ apiKey: apiKey.trim(), model: model.trim() }),
  clear: () => set({ apiKey: "", model: "" }),
}));
