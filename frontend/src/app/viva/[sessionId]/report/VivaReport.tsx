"use client";

import { ArrowLeft, Download, RotateCcw } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ScoreRing } from "@/components/ExaminerCard";
import { ThemeToggle } from "@/components/ThemeToggle";
import { Button, buttonVariants } from "@/components/ui/button";
import { PaneState, Skeleton } from "@/components/ui/skeleton";
import { api, ApiError, exportUrls } from "@/lib/api";
import type { VivaSession } from "@/lib/schemas";
import { CATEGORY_LABELS, cn } from "@/lib/utils";

export function VivaReport({ sessionId }: { sessionId: string }) {
  const router = useRouter();
  const [s, setS] = useState<VivaSession | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [retrying, setRetrying] = useState(false);
  useEffect(() => {
    api.viva(sessionId).then(setS).catch((e) => setError(e instanceof ApiError ? e.message : "Couldn't load the report."));
  }, [sessionId]);

  if (error) return <PaneState title="Report unavailable">{error}</PaneState>;
  if (!s) return <div className="mx-auto mt-24 max-w-3xl space-y-3 px-4"><Skeleton className="h-24" /><Skeleton className="h-48" /></div>;

  const weakTopics = s.weak_topics.filter((t) => t.score < 60);
  const weakest = s.weak_categories[0];
  const retry = async () => {
    setRetrying(true);
    try {
      const focus = weakTopics[0]?.name ?? weakest?.name;
      const n = await api.createViva(s.snapshot_id, s.difficulty, 5, focus);
      router.push(`/viva/${n.id}`);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Couldn't start a new session.");
    }
  };

  return (
    <div className="min-h-full">
      <header className="flex items-center gap-3 border-b border-border px-4 py-3">
        <Link href={`/repo/${s.snapshot_id}`} className="flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
          <ArrowLeft className="h-4 w-4" /> Workspace
        </Link>
        <div className="ml-auto"><ThemeToggle /></div>
      </header>
      <main id="main" className="mx-auto max-w-3xl px-4 py-10" data-testid="viva-report">
        <div className="flex items-center gap-6">
          <ScoreRing score={s.overall_score} size={104} />
          <div>
            <h1 className="text-2xl font-semibold">Your viva report</h1>
            <p className="mt-1 text-sm text-muted-foreground">
              {s.questions.filter((q) => q.status === "answered").length} answered · {s.questions.filter((q) => q.status === "skipped").length} skipped · <span className="capitalize">{s.difficulty}</span>
            </p>
          </div>
        </div>

        <section className="mt-10" aria-labelledby="by-cat">
          <h2 id="by-cat" className="text-sm font-medium">Score by category</h2>
          <ul className="mt-3 space-y-2">
            {s.weak_categories.map((c) => (
              <li key={c.name} className="grid grid-cols-[140px_1fr_40px] items-center gap-3 text-sm">
                <span className="truncate">{CATEGORY_LABELS[c.name] ?? c.name}</span>
                <span className="h-2 overflow-hidden rounded-full bg-muted" role="meter" aria-valuenow={c.score} aria-valuemin={0} aria-valuemax={100} aria-label={`${CATEGORY_LABELS[c.name] ?? c.name} score`}>
                  <span className={cn("block h-full rounded-full", c.score >= 70 ? "bg-success" : c.score >= 40 ? "bg-warning" : "bg-destructive")} style={{ width: `${Math.max(2, c.score)}%` }} />
                </span>
                <span className="text-right tabular-nums">{Math.round(c.score)}</span>
              </li>
            ))}
          </ul>
        </section>

        {weakTopics.length ? (
          <section className="mt-10" aria-labelledby="weak">
            <h2 id="weak" className="text-sm font-medium">Revise first</h2>
            <ul className="mt-3 space-y-1.5 text-sm">
              {weakTopics.map((t) => (
                <li key={t.name}>
                  <Link className="font-mono text-primary underline-offset-2 hover:underline" href={`/repo/${s.snapshot_id}?cite=${encodeURIComponent(`${t.name}:1-1`)}`}>{t.name}</Link>
                  <span className="ml-2 text-muted-foreground">average {Math.round(t.score)}</span>
                </li>
              ))}
            </ul>
          </section>
        ) : null}

        <div className="mt-10 flex flex-wrap gap-2">
          <Button onClick={() => void retry()} disabled={retrying || (!weakTopics.length && !weakest)}>
            <RotateCcw className="h-4 w-4" /> Retry weak spots
          </Button>
          <a className={buttonVariants({ variant: "outline" })} href={exportUrls.vivaReport(s.id)} download>
            <Download className="h-4 w-4" /> Export report (.md)
          </a>
          <a className={buttonVariants({ variant: "outline" })} href={exportUrls.anki(s.id)} download>
            <Download className="h-4 w-4" /> Anki (.csv)
          </a>
        </div>
      </main>
    </div>
  );
}
