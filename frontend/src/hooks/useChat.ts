"use client";

import { useCallback, useRef, useState } from "react";
import { API_BASE, ApiError, byokHeaders, toApiError } from "@/lib/api";
import { CitationSchema, DoneSchema, TraceStepSchema, type Citation, type TraceStep } from "@/lib/schemas";
import { readSSE } from "@/lib/sse";
import type { Level } from "@/lib/store";

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations: Citation[];
  trace: TraceStep[];
  streaming?: boolean;
  lowConfidence?: boolean;
  badCitations?: Citation[];
  error?: string;
  errorCode?: string;
  feedback?: 1 | -1 | null;
  retrying?: boolean;
}

let counter = 0;
const localId = () => `local-${Date.now()}-${counter++}`;

export function useChat(snapshotId: string, onUsage?: (used: number, budget: number) => void) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [streaming, setStreaming] = useState(false);
  const conversationId = useRef<string | null>(null);
  const abort = useRef<AbortController | null>(null);

  const patch = useCallback((id: string, fn: (m: ChatMessage) => ChatMessage) => {
    setMessages((ms) => ms.map((m) => (m.id === id ? fn(m) : m)));
  }, []);

  const send = useCallback(
    async (text: string, level: Level, attempt = 0): Promise<void> => {
      const question = text.trim();
      if (!question || (streaming && attempt === 0)) return;
      const assistantId = localId();
      if (attempt === 0) {
        setMessages((ms) => [
          ...ms,
          { id: localId(), role: "user", content: question, citations: [], trace: [] },
          { id: assistantId, role: "assistant", content: "", citations: [], trace: [], streaming: true },
        ]);
      } else {
        setMessages((ms) => [
          ...ms,
          { id: assistantId, role: "assistant", content: "", citations: [], trace: [], streaming: true },
        ]);
      }
      setStreaming(true);
      const controller = new AbortController();
      abort.current = controller;
      let gotDone = false;
      try {
        const res = await fetch(`${API_BASE}/snapshots/${snapshotId}/chat`, {
          method: "POST",
          headers: { "Content-Type": "application/json", Accept: "text/event-stream", ...byokHeaders() },
          body: JSON.stringify({ message: question, level, conversation_id: conversationId.current }),
          signal: controller.signal,
        });
        if (!res.ok || !res.body) throw await toApiError(res);
        for await (const ev of readSSE(res.body, controller.signal)) {
          const data: unknown = JSON.parse(ev.data);
          switch (ev.event) {
            case "meta":
              conversationId.current = (data as { conversation_id: string }).conversation_id;
              break;
            case "token":
              patch(assistantId, (m) => ({ ...m, content: m.content + (data as { text: string }).text, retrying: false }));
              break;
            case "citation": {
              const c = CitationSchema.safeParse(data);
              if (c.success) patch(assistantId, (m) => ({ ...m, citations: [...m.citations, c.data] }));
              break;
            }
            case "trace_step": {
              const s = TraceStepSchema.safeParse(data);
              if (s.success) patch(assistantId, (m) => ({ ...m, trace: [...m.trace, s.data] }));
              break;
            }
            case "retry":
              // the verifier rejected the draft; the explainer is rewriting it
              patch(assistantId, (m) => ({ ...m, content: "", citations: [], retrying: true }));
              break;
            case "done": {
              const d = DoneSchema.parse(data);
              gotDone = true;
              conversationId.current = d.conversation_id;
              patch(assistantId, (m) => ({
                ...m,
                id: d.message_id,
                content: d.content || m.content,
                citations: d.citations,
                lowConfidence: d.low_confidence,
                badCitations: d.bad_citations,
                streaming: false,
                retrying: false,
              }));
              onUsage?.(d.usage.used, d.usage.budget);
              break;
            }
            case "error": {
              const e = data as { code: string; message: string };
              patch(assistantId, (m) => ({ ...m, streaming: false, error: e.message, errorCode: e.code }));
              gotDone = true;
              break;
            }
          }
        }
        if (!gotDone && !controller.signal.aborted && attempt === 0) {
          // SSE dropped: auto-retry once, then show a banner (UX_FLOWS: offline/SSE dropped)
          setMessages((ms) => ms.filter((m) => m.id !== assistantId));
          return send(question, level, 1);
        }
        if (!gotDone && !controller.signal.aborted) {
          patch(assistantId, (m) => ({ ...m, streaming: false, error: "The connection dropped. Please try again.", errorCode: "offline" }));
        }
      } catch (err) {
        if (controller.signal.aborted) {
          patch(assistantId, (m) => ({ ...m, streaming: false, content: m.content || "_Stopped._" }));
        } else if (err instanceof ApiError) {
          patch(assistantId, (m) => ({ ...m, streaming: false, error: err.message, errorCode: err.code }));
        } else {
          patch(assistantId, (m) => ({ ...m, streaming: false, error: "Couldn't reach the server. Check your connection and retry.", errorCode: "offline" }));
        }
      } finally {
        setStreaming(false);
        abort.current = null;
      }
    },
    [patch, snapshotId, streaming, onUsage],
  );

  const stop = useCallback(() => abort.current?.abort(), []);
  const setFeedback = useCallback((id: string, v: 1 | -1) => patch(id, (m) => ({ ...m, feedback: v })), [patch]);

  return { messages, streaming, send, stop, setFeedback };
}
