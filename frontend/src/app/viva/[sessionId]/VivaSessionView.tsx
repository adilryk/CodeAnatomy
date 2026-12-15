"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { FeedbackCard, QuestionCard } from "@/components/ExaminerCard";
import { ThemeToggle } from "@/components/ThemeToggle";
import { Button } from "@/components/ui/button";
import { PaneState, Skeleton } from "@/components/ui/skeleton";
import { api, ApiError } from "@/lib/api";
import type { VivaQuestion, VivaSession } from "@/lib/schemas";

export function VivaSessionView({ sessionId }: { sessionId: string }) {
  const router = useRouter();
  const [session, setSession] = useState<VivaSession | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<VivaQuestion | null>(null);

  const load = useCallback(async () => {
    try {
      const s = await api.viva(sessionId);
      setSession(s);
      try {
        sessionStorage.setItem(`cv-viva-${s.snapshot_id}`, s.id);
      } catch {
        /* ignore */
      }
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Couldn't load the session.");
    }
  }, [sessionId]);
  useEffect(() => void load(), [load]);

  if (error) return <PaneState title="Session unavailable" action={<Button variant="outline" onClick={() => void load()}>Retry</Button>}>{error}</PaneState>;
  if (!session) return <div className="mx-auto mt-24 max-w-2xl space-y-3 px-4"><Skeleton className="h-6 w-40" /><Skeleton className="h-56" /></div>;

  const total = session.questions.length;
  const current = session.questions.find((q) => q.status === "pending");
  const index = current ? session.questions.indexOf(current) : total;
  const answeredCount = session.questions.filter((q) => q.status !== "pending").length;

  const submit = async (answer: string, skip = false) => {
    if (!current) return;
    setBusy(true);
    try {
      const graded = await api.answer(sessionId, current.id, answer, skip);
      setFeedback(graded);
      setSession({ ...session, questions: session.questions.map((q) => (q.id === graded.id ? graded : q)) });
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Couldn't submit your answer.");
    } finally {
      setBusy(false);
    }
  };

  const next = () => {
    setFeedback(null);
    if (!session.questions.some((q) => q.status === "pending")) router.push(`/viva/${sessionId}/report`);
  };

  return (
    <div className="min-h-full">
      <header className="flex items-center gap-3 border-b border-border px-4 py-3">
        <Link href={`/repo/${session.snapshot_id}`} className="flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
          <ArrowLeft className="h-4 w-4" /> Workspace
        </Link>
        <p className="text-sm font-medium">Examiner mode · <span className="capitalize">{session.difficulty}</span></p>
        <div className="ml-auto flex items-center gap-3">
          <div className="h-1.5 w-32 overflow-hidden rounded-full bg-muted" role="progressbar" aria-valuenow={answeredCount} aria-valuemax={total} aria-label="Session progress">
            <div className="h-full bg-primary" style={{ width: `${(answeredCount / total) * 100}%` }} />
          </div>
          <ThemeToggle />
        </div>
      </header>
      <main id="main" className="mx-auto max-w-2xl px-4 py-10">
        {feedback ? (
          <FeedbackCard q={feedback} snapshotId={session.snapshot_id} onNext={next} last={!session.questions.some((q) => q.status === "pending")} />
        ) : current ? (
          <QuestionCard q={current} index={index} total={total} busy={busy} onSubmit={(a) => void submit(a)} onSkip={() => void submit("", true)} />
        ) : (
          <PaneState title="Session complete" action={<Link className="text-primary underline" href={`/viva/${sessionId}/report`}>See your report</Link>} />
        )}
      </main>
    </div>
  );
}
