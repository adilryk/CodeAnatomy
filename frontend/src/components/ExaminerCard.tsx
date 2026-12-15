"use client";

import { Check, CircleAlert, Loader2, Timer, X } from "lucide-react";
import { useEffect, useState } from "react";
import { citationKey, parseRef, type CitationRef } from "@/lib/citations";
import type { VivaQuestion } from "@/lib/schemas";
import { CATEGORY_LABELS, cn } from "@/lib/utils";
import { CitationChip } from "./CitationChip";
import { Markdown } from "./Markdown";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";
import { Textarea } from "./ui/input";

export function QuestionCard({ q, index, total, onSubmit, onSkip, busy }: { q: VivaQuestion; index: number; total: number; onSubmit: (a: string) => void; onSkip: () => void; busy: boolean }) {
  const [answer, setAnswer] = useState("");
  const [timer, setTimer] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  useEffect(() => {
    setAnswer("");
    setElapsed(0);
  }, [q.id]);
  useEffect(() => {
    if (!timer) return;
    const t = setInterval(() => setElapsed((e) => e + 1), 1000);
    return () => clearInterval(t);
  }, [timer]);
  return (
    <article className="rounded-xl border border-border bg-card p-6 shadow-sm" aria-labelledby="q-text" data-testid="question-card">
      <div className="flex items-center justify-between gap-2">
        <Badge>{CATEGORY_LABELS[q.category] ?? q.category}</Badge>
        <span className="text-xs text-muted-foreground">Question {index + 1} of {total}</span>
      </div>
      <h2 id="q-text" className="mt-4 text-lg font-medium leading-snug">{q.text}</h2>
      <Textarea
        className="mt-5 min-h-[160px]"
        value={answer}
        onChange={(e) => setAnswer(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && (e.metaKey || e.ctrlKey) && answer.trim()) onSubmit(answer);
        }}
        placeholder="Answer as you would out loud in your viva…"
        aria-label="Your answer"
        autoFocus
      />
      <div className="mt-4 flex flex-wrap items-center gap-2">
        <Button onClick={() => onSubmit(answer)} disabled={busy || !answer.trim()}>
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null} Submit
        </Button>
        <Button variant="ghost" onClick={onSkip} disabled={busy}>Skip</Button>
        <button type="button" onClick={() => setTimer((t) => !t)} aria-pressed={timer} className={cn("ml-auto flex items-center gap-1 text-xs", timer ? "text-primary" : "text-muted-foreground")}>
          <Timer className="h-3.5 w-3.5" /> {timer ? `${Math.floor(elapsed / 60)}:${String(elapsed % 60).padStart(2, "0")}` : "Timer"}
        </button>
      </div>
    </article>
  );
}

export function ScoreRing({ score, size = 72 }: { score: number; size?: number }) {
  const r = size / 2 - 6;
  const c = 2 * Math.PI * r;
  const color = score >= 70 ? "hsl(var(--success))" : score >= 40 ? "hsl(var(--warning))" : "hsl(var(--destructive))";
  return (
    <svg width={size} height={size} role="img" aria-label={`Score ${Math.round(score)} out of 100`}>
      <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="hsl(var(--muted))" strokeWidth={6} />
      <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={color} strokeWidth={6} strokeDasharray={c} strokeDashoffset={c * (1 - score / 100)} strokeLinecap="round" transform={`rotate(-90 ${size / 2} ${size / 2})`} />
      <text x="50%" y="50%" dominantBaseline="central" textAnchor="middle" className="fill-foreground text-sm font-semibold">{Math.round(score)}</text>
    </svg>
  );
}

export function FeedbackCard({ q, snapshotId, onNext, last }: { q: VivaQuestion; snapshotId: string; onNext: () => void; last: boolean }) {
  const href = (c: CitationRef) => `/repo/${snapshotId}?cite=${encodeURIComponent(citationKey(c))}`;
  const refs = (q.code_refs ?? []).map(parseRef).filter((r): r is CitationRef => r !== null);
  return (
    <article className="rounded-xl border border-border bg-card p-6 shadow-sm" data-testid="feedback-card">
      <div className="flex items-start gap-4">
        <ScoreRing score={q.score ?? 0} />
        <div className="min-w-0">
          <Badge variant="outline">{CATEGORY_LABELS[q.category] ?? q.category}</Badge>
          <h2 className="mt-2 font-medium">{q.text}</h2>
        </div>
      </div>
      {q.feedback_md ? <div className="mt-4"><Markdown text={q.feedback_md} /></div> : null}
      <ul className="mt-4 space-y-1.5 text-sm">
        {(q.covered ?? []).map((p) => <li key={`c-${p}`} className="flex gap-2"><Check className="mt-0.5 h-4 w-4 shrink-0 text-success" aria-label="Covered" /> {p}</li>)}
        {(q.missed ?? []).map((p) => <li key={`m-${p}`} className="flex gap-2 text-muted-foreground"><X className="mt-0.5 h-4 w-4 shrink-0 text-destructive" aria-label="Missed" /> {p}</li>)}
        {(q.incorrect ?? []).map((p) => <li key={`i-${p}`} className="flex gap-2"><CircleAlert className="mt-0.5 h-4 w-4 shrink-0 text-warning" aria-label="Incorrect claim" /> {p}</li>)}
      </ul>
      {q.model_answer ? (
        <div className="mt-5 rounded-md bg-muted/60 p-3">
          <p className="mb-1 text-xs font-medium uppercase tracking-wide text-muted-foreground">Model answer</p>
          <Markdown text={q.model_answer} citationHref={href} />
        </div>
      ) : null}
      {refs.length ? (
        <p className="mt-3 text-xs text-muted-foreground">
          Show code: {refs.map((r) => <CitationChip key={citationKey(r)} citation={r} href={href(r)} />)}
        </p>
      ) : null}
      <Button className="mt-5" onClick={onNext}>{last ? "See your report" : "Next question"}</Button>
    </article>
  );
}
