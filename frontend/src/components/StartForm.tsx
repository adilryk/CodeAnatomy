"use client";

import { ArrowRight, Check, Github, Loader2, Sparkles } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useSnapshot } from "@/hooks/useSnapshot";
import { api, ApiError } from "@/lib/api";
import { parseGitHubUrl } from "@/lib/github";
import { cn, formatNumber } from "@/lib/utils";
import { Button } from "./ui/button";
import { Input } from "./ui/input";

const STAGES = [
  { key: "fetching", label: "Fetching" },
  { key: "parsing", label: "Parsing" },
  { key: "indexing", label: "Indexing" },
  { key: "summarizing", label: "Summarizing" },
] as const;

const SUPPORTED = "Python, JavaScript, TypeScript, Java, Go, C and C++";
const APP_SLUG = process.env.NEXT_PUBLIC_GITHUB_APP_SLUG;

export function StartForm() {
  const router = useRouter();
  const [url, setUrl] = useState("");
  const [touched, setTouched] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [snapshotId, setSnapshotId] = useState<string | null>(null);
  const { snapshot } = useSnapshot(snapshotId);
  const valid = parseGitHubUrl(url) !== null;

  useEffect(() => {
    if (snapshot?.status === "ready") router.push(`/repo/${snapshot.id}`);
  }, [snapshot, router]);

  const start = async (repoUrl: string, ref?: string | null) => {
    setError(null);
    setSubmitting(true);
    try {
      const res = await api.createRepo(repoUrl, ref ?? undefined);
      setSnapshotId(res.snapshot_id);
    } catch (e) {
      setError(e instanceof ApiError ? e : null);
      if (!(e instanceof ApiError)) setError(new ApiError(0, { code: "upstream_error", detail: "Couldn't reach CodeAnatomy. Is the backend running?", status: 0 }));
    } finally {
      setSubmitting(false);
    }
  };

  const onSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setTouched(true);
    const parsed = parseGitHubUrl(url);
    if (!parsed) return; // invalid → inline error, no request
    void start(url.trim(), parsed.ref);
  };

  const demo = async () => {
    setError(null);
    try {
      const d = await api.demo();
      setUrl(d.url);
      await start(d.url, d.ref);
    } catch (e) {
      if (e instanceof ApiError) setError(e);
    }
  };

  if (snapshotId && snapshot?.status !== "failed") {
    const current = snapshot?.stage ?? "queued";
    const idx = Math.max(0, STAGES.findIndex((s) => s.key === current));
    const stats = snapshot?.stats ?? {};
    return (
      <div className="w-full max-w-xl rounded-xl border border-border bg-card p-6 shadow-sm" role="status" aria-live="polite" data-testid="index-progress">
        <div className="flex items-center justify-between">
          <p className="font-medium">{snapshot?.repo ?? "Preparing…"}</p>
          <span className="text-sm text-muted-foreground">{snapshot?.progress ?? 0}%</span>
        </div>
        <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-muted">
          <div className="h-full rounded-full bg-primary transition-all" style={{ width: `${snapshot?.progress ?? 2}%` }} />
        </div>
        <ol className="mt-5 grid grid-cols-4 gap-2 text-xs">
          {STAGES.map((s, i) => {
            const done = i < idx || snapshot?.status === "ready";
            const active = i === idx && snapshot?.status !== "ready";
            return (
              <li key={s.key} className={cn("flex items-center gap-1.5", done ? "text-success" : active ? "text-foreground" : "text-muted-foreground")}>
                {done ? <Check className="h-3.5 w-3.5" /> : active ? <Loader2 className="h-3.5 w-3.5 animate-spin motion-reduce:animate-none" /> : <span className="h-3.5 w-3.5 rounded-full border border-current" />}
                {s.label}
              </li>
            );
          })}
        </ol>
        <p className="mt-4 text-xs text-muted-foreground">
          {typeof stats.files === "number" ? `${formatNumber(stats.files)} files` : "Downloading…"}
          {typeof stats.symbols === "number" ? ` · ${formatNumber(stats.symbols)} symbols` : ""}
          {typeof stats.chunks === "number" ? ` · ${formatNumber(stats.chunks)} chunks` : ""}
        </p>
        <button type="button" className="mt-3 text-xs text-muted-foreground underline" onClick={() => setSnapshotId(null)}>
          Cancel
        </button>
      </div>
    );
  }

  const failed = snapshot?.status === "failed" ? snapshot : null;
  const showInvalid = touched && url.length > 0 && !valid;
  return (
    <div className="w-full max-w-xl">
      <form onSubmit={onSubmit} className="flex flex-col gap-2 sm:flex-row" noValidate>
        <label htmlFor="repo-url" className="sr-only">
          Paste a GitHub repo URL
        </label>
        <Input
          id="repo-url"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          onBlur={() => setTouched(true)}
          placeholder="Paste a GitHub repo URL — github.com/owner/name"
          aria-invalid={showInvalid}
          aria-describedby="repo-url-help"
          className="h-11 text-base"
          autoFocus
        />
        <Button type="submit" size="lg" disabled={submitting}>
          {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : <ArrowRight className="h-4 w-4" />} Analyze
        </Button>
      </form>
      <p id="repo-url-help" className={cn("mt-2 min-h-5 text-sm", showInvalid ? "text-destructive" : "text-muted-foreground")} role={showInvalid ? "alert" : undefined}>
        {showInvalid ? "That isn't a GitHub repository URL. Try github.com/owner/name." : `Public repos work instantly. Supports ${SUPPORTED}.`}
      </p>
      <div className="mt-3 flex items-center gap-3">
        <Button variant="outline" onClick={demo} disabled={submitting}>
          <Sparkles className="h-4 w-4" /> Try a demo repo
        </Button>
      </div>
      {(error || failed) ? (
        <div role="alert" className="mt-4 rounded-md border border-destructive/30 bg-destructive/5 p-3 text-sm">
          <p className="font-medium text-destructive">{failed ? "Indexing failed" : "We couldn't start"}</p>
          <p className="mt-1 text-muted-foreground">{failed?.error ?? error?.message}</p>
          {error?.code === "unsupported_language" || failed?.error_code === "unsupported_language" ? <p className="mt-1 text-muted-foreground">Supported: {SUPPORTED}.</p> : null}
          {error?.code === "rate_limited" && error.problem.retry_after ? <p className="mt-1 text-muted-foreground">You can try again in about {Math.ceil(error.problem.retry_after / 60)} minute(s).</p> : null}
          {error?.code === "budget_exceeded" ? <a className="mt-1 inline-block text-primary underline" href="/settings">Add your own API key</a> : null}
          {error?.code === "not_found" && APP_SLUG ? (
            <a className="mt-2 inline-flex items-center gap-1.5 text-primary underline" href={`https://github.com/apps/${APP_SLUG}/installations/new`}>
              <Github className="h-4 w-4" /> Private repo? Connect GitHub (read-only)
            </a>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
