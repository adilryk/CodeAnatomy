"use client";

import { CircleStop, Lightbulb, SendHorizontal, ThumbsDown, ThumbsUp, TriangleAlert } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useChat, type ChatMessage } from "@/hooks/useChat";
import { api } from "@/lib/api";
import type { Usage } from "@/lib/schemas";
import { useApiKey, useWorkspace, type Level } from "@/lib/store";
import { cn } from "@/lib/utils";
import { Markdown } from "../Markdown";
import { TracePath } from "../TracePath";
import { Button } from "../ui/button";
import { Textarea } from "../ui/input";

interface Props {
  snapshotId: string;
  suggestions: string[];
  usage: Usage | null;
  onUsage: (used: number, budget: number) => void;
}

export function ChatPane({ snapshotId, suggestions, usage, onUsage }: Props) {
  const { messages, streaming, send, stop, setFeedback } = useChat(snapshotId, onUsage);
  const level = useWorkspace((s) => s.level);
  const setLevel = useWorkspace((s) => s.setLevel);
  const pending = useWorkspace((s) => s.pendingQuestion);
  const consumeQuestion = useWorkspace((s) => s.consumeQuestion);
  const byok = useApiKey((s) => Boolean(s.apiKey));
  const [input, setInput] = useState("");
  const listRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const budgetUsed = !byok && usage && !usage.offline_mode && usage.used >= usage.budget;
  const lastError = [...messages].reverse().find((m) => m.role === "assistant")?.errorCode;
  const blocked = budgetUsed || lastError === "budget_exceeded" || lastError === "service_disabled";

  useEffect(() => {
    if (!pending || streaming) return;
    const q = consumeQuestion();
    if (q) void send(q, level);
  }, [pending, streaming, consumeQuestion, send, level]);

  useEffect(() => {
    const el = listRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages]);

  const submit = () => {
    if (!input.trim() || streaming || blocked) return;
    void send(input, level);
    setInput("");
  };

  return (
    <section aria-label="Chat" id="pane-chat" tabIndex={-1} className="flex h-full min-h-0 flex-col">
      <div className="flex h-10 shrink-0 items-center justify-between border-b border-border px-3">
        <h2 className="text-sm font-medium">Chat</h2>
        <div role="radiogroup" aria-label="Explanation level" className="flex rounded-md bg-muted p-0.5 text-xs">
          {(["beginner", "viva"] as Level[]).map((l) => (
            <button
              key={l}
              role="radio"
              aria-checked={level === l}
              onClick={() => setLevel(l)}
              className={cn("rounded px-2.5 py-1 font-medium", level === l ? "bg-background shadow-sm" : "text-muted-foreground")}
            >
              {l === "beginner" ? "Beginner" : "Viva-ready"}
            </button>
          ))}
        </div>
      </div>

      <div ref={listRef} className="min-h-0 flex-1 space-y-4 overflow-y-auto p-3" aria-live="polite" aria-busy={streaming}>
        {messages.length === 0 ? (
          <div className="mx-auto max-w-md pt-6 text-center">
            <Lightbulb className="mx-auto h-6 w-6 text-primary" />
            <p className="mt-2 text-sm font-medium">Ask something or pick a suggestion</p>
            <p className="mt-1 text-xs text-muted-foreground">Answers cite the exact lines they rely on — click a chip to see the code.</p>
            <div className="mt-4 flex flex-col gap-2" data-testid="suggestions">
              {suggestions.map((s) => (
                <button key={s} type="button" onClick={() => void send(s, level)} className="rounded-md border border-border bg-card px-3 py-2 text-left text-sm hover:border-primary/50 hover:bg-primary/5">
                  {s}
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((m) => <Bubble key={m.id} m={m} onFeedback={(v) => { setFeedback(m.id, v); void api.feedback(m.id, v).catch(() => {}); }} />)
        )}
      </div>

      <div className="shrink-0 border-t border-border p-3">
        {blocked ? (
          <p className="mb-2 rounded-md bg-warning/10 px-3 py-2 text-xs text-warning" role="alert">
            Budget used — it resets at {usage ? new Date(usage.resets_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "midnight UTC"},
            or <Link href="/settings" className="underline">add your own API key</Link>.
          </p>
        ) : null}
        <form
          className="flex items-end gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            submit();
          }}
        >
          <Textarea
            ref={inputRef}
            value={input}
            disabled={Boolean(blocked)}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
                e.preventDefault();
                submit();
              } else if (e.key === "Escape" && streaming) {
                stop();
              }
            }}
            rows={2}
            maxLength={4000}
            placeholder="Ask about the code… (Ctrl/Cmd+Enter to send)"
            aria-label="Your question"
            id="chat-input"
          />
          {streaming ? (
            <Button type="button" variant="outline" size="icon" className="h-10 w-10" onClick={stop} aria-label="Stop generating">
              <CircleStop className="h-4 w-4" />
            </Button>
          ) : (
            <Button type="submit" size="icon" className="h-10 w-10" disabled={!input.trim() || Boolean(blocked)} aria-label="Send">
              <SendHorizontal className="h-4 w-4" />
            </Button>
          )}
        </form>
      </div>
    </section>
  );
}

function Bubble({ m, onFeedback }: { m: ChatMessage; onFeedback: (v: 1 | -1) => void }) {
  if (m.role === "user") {
    return (
      <div className="ml-8 rounded-lg bg-primary/10 px-3 py-2 text-sm" data-testid="user-message">
        {m.content}
      </div>
    );
  }
  return (
    <article className="mr-2" data-testid="assistant-message" aria-busy={m.streaming}>
      {m.trace.length ? <TracePath steps={m.trace} /> : null}
      {m.lowConfidence ? (
        <p role="alert" className="mb-2 flex items-center gap-1.5 rounded-md bg-warning/10 px-2.5 py-1.5 text-xs text-warning">
          <TriangleAlert className="h-3.5 w-3.5" /> Some citations couldn&apos;t be verified — they&apos;re marked with a dashed border.
        </p>
      ) : null}
      {m.retrying ? <p className="mb-1 text-xs text-muted-foreground">Double-checking citations…</p> : null}
      {m.content ? <Markdown text={m.content} invalid={m.badCitations} /> : m.streaming ? <TypingDots /> : null}
      {m.error ? (
        <p role="alert" className="mt-1 rounded-md bg-destructive/10 px-2.5 py-1.5 text-xs text-destructive">
          {m.error}
        </p>
      ) : null}
      {!m.streaming && !m.error && !m.id.startsWith("local-") ? (
        <div className="mt-1 flex gap-1">
          <Button variant="ghost" size="icon" className={cn("h-6 w-6", m.feedback === 1 && "text-success")} aria-label="Helpful" aria-pressed={m.feedback === 1} onClick={() => onFeedback(1)}>
            <ThumbsUp className="h-3 w-3" />
          </Button>
          <Button variant="ghost" size="icon" className={cn("h-6 w-6", m.feedback === -1 && "text-destructive")} aria-label="Not helpful" aria-pressed={m.feedback === -1} onClick={() => onFeedback(-1)}>
            <ThumbsDown className="h-3 w-3" />
          </Button>
        </div>
      ) : null}
    </article>
  );
}

function TypingDots() {
  return (
    <span className="inline-flex gap-1 py-2" aria-label="Thinking">
      {[0, 1, 2].map((i) => (
        <span key={i} className="h-1.5 w-1.5 animate-bounce rounded-full bg-muted-foreground motion-reduce:animate-none" style={{ animationDelay: `${i * 120}ms` }} />
      ))}
    </span>
  );
}
