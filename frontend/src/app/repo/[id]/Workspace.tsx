"use client";

import { Code2, FolderTree, MessagesSquare, PanelLeft, Settings } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Panel, PanelGroup, PanelResizeHandle } from "react-resizable-panels";
import { ExaminerModal } from "@/components/ExaminerModal";
import { ExportMenu } from "@/components/ExportMenu";
import { ChatPane } from "@/components/panes/ChatPane";
import { CodePane } from "@/components/panes/CodePane";
import { ContextPane } from "@/components/panes/ContextPane";
import { QuickJump } from "@/components/QuickJump";
import { ThemeToggle } from "@/components/ThemeToggle";
import { Button } from "@/components/ui/button";
import { PaneState } from "@/components/ui/skeleton";
import { UsageMeter } from "@/components/UsageMeter";
import { useHotkeys } from "@/hooks/useHotkeys";
import { useMediaQuery } from "@/hooks/useMediaQuery";
import { useSnapshot } from "@/hooks/useSnapshot";
import { useUsage } from "@/hooks/useUsage";
import { api, ApiError } from "@/lib/api";
import { parseRef } from "@/lib/citations";
import type { TreeEntry } from "@/lib/schemas";
import { useWorkspace, type MobileTab } from "@/lib/store";
import { cn, shortSha } from "@/lib/utils";

export function Workspace({ snapshotId }: { snapshotId: string }) {
  const { snapshot, error: snapError } = useSnapshot(snapshotId);
  const { usage, update } = useUsage();
  const [tree, setTree] = useState<TreeEntry[] | null>(null);
  const [treeError, setTreeError] = useState<string | null>(null);
  const [summary, setSummary] = useState<string | null>(null);
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const [jumpOpen, setJumpOpen] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const wide = useMediaQuery("(min-width: 1280px)");
  const tablet = useMediaQuery("(min-width: 768px)");
  const { mobileTab, setMobileTab, reset } = useWorkspace();
  const ready = snapshot?.status === "ready";

  useEffect(() => reset, [reset, snapshotId]);

  const loadContext = useCallback(async () => {
    setTreeError(null);
    try {
      const [t, s] = await Promise.all([api.tree(snapshotId), api.summary(snapshotId)]);
      setTree(t);
      setSummary(s.summary_md);
      setSuggestions(s.suggested_questions);
    } catch (e) {
      setTreeError(e instanceof ApiError ? e.message : "Couldn't load this repository.");
    }
  }, [snapshotId]);

  useEffect(() => {
    if (ready) void loadContext();
  }, [ready, loadContext]);

  // deep link from the viva pages: /repo/<id>?cite=path:start-end
  const openCitation = useWorkspace((s) => s.openCitation);
  useEffect(() => {
    if (!ready) return;
    const cite = new URLSearchParams(window.location.search).get("cite");
    const ref = cite ? parseRef(cite) : null;
    if (ref) openCitation(ref);
  }, [ready, openCitation]);

  const focusPane = (id: string) => () => document.getElementById(id)?.focus();
  const hotkeys = useMemo(
    () => ({
      "mod+k": () => setJumpOpen(true),
      "alt+1": focusPane("pane-context"),
      "alt+2": () => document.getElementById("chat-input")?.focus(),
      "alt+3": focusPane("pane-code"),
    }),
    [],
  );
  useHotkeys(hotkeys);

  if (snapError) {
    return <PaneState title="Repository not found" action={<Link className="text-primary underline" href="/">Analyze a repository</Link>}>This snapshot doesn&apos;t exist or was deleted.</PaneState>;
  }
  if (!snapshot || !ready) {
    return (
      <PaneState
        title={snapshot?.status === "failed" ? "Indexing failed" : "Preparing the workspace…"}
        action={snapshot?.status === "failed" ? <Link className="text-primary underline" href="/">Try another repository</Link> : null}
      >
        {snapshot?.status === "failed" ? snapshot.error : snapshot ? `${snapshot.stage} · ${snapshot.progress}%` : "Loading"}
      </PaneState>
    );
  }

  const context = <ContextPane snapshotId={snapshotId} tree={tree} treeError={treeError} summary={summary} onRetry={() => void loadContext()} />;
  const chat = <ChatPane snapshotId={snapshotId} suggestions={suggestions} usage={usage} onUsage={update} />;
  const code = <CodePane snapshotId={snapshotId} />;

  return (
    <div className="flex h-dvh flex-col">
      <header className="flex h-12 shrink-0 items-center gap-2 border-b border-border px-3">
        {!wide && tablet ? (
          <Button variant="ghost" size="icon" aria-label="Toggle files panel" onClick={() => setDrawer((d) => !d)}>
            <PanelLeft className="h-4 w-4" />
          </Button>
        ) : null}
        <Link href="/" className="font-semibold tracking-tight">
          C<span className="text-primary">V</span>
        </Link>
        <div className="min-w-0">
          <p className="truncate text-sm font-medium" data-testid="repo-name">{snapshot.repo}</p>
        </div>
        <code className="hidden rounded bg-muted px-1.5 py-0.5 text-[11px] text-muted-foreground sm:inline" title={snapshot.commit_sha}>
          {shortSha(snapshot.commit_sha)}
        </code>
        <div className="ml-auto flex items-center gap-2">
          <UsageMeter usage={usage} />
          <ExaminerModal snapshotId={snapshotId} />
          <ExportMenu snapshotId={snapshotId} />
          <Link href="/settings" aria-label="Settings" className="rounded p-1.5 text-muted-foreground hover:bg-muted"><Settings className="h-4 w-4" /></Link>
          <ThemeToggle />
        </div>
      </header>

      <main id="main" className="relative min-h-0 flex-1">
        {wide ? (
          <PanelGroup direction="horizontal" autoSaveId="cv-panes">
            <Panel defaultSize={20} minSize={14} className="border-r border-border">{context}</Panel>
            <PanelResizeHandle className="w-1 bg-transparent transition-colors hover:bg-primary/30" />
            <Panel defaultSize={38} minSize={26}>{chat}</Panel>
            <PanelResizeHandle className="w-1 bg-transparent transition-colors hover:bg-primary/30" />
            <Panel defaultSize={42} minSize={24} className="border-l border-border">{code}</Panel>
          </PanelGroup>
        ) : tablet ? (
          <>
            <PanelGroup direction="horizontal">
              <Panel defaultSize={48} minSize={30}>{chat}</Panel>
              <PanelResizeHandle className="w-1 hover:bg-primary/30" />
              <Panel defaultSize={52} minSize={30} className="border-l border-border">{code}</Panel>
            </PanelGroup>
            {drawer ? (
              <div className="absolute inset-y-0 left-0 z-30 w-80 border-r border-border bg-background shadow-xl" role="dialog" aria-label="Files">
                {context}
              </div>
            ) : null}
          </>
        ) : (
          <div className="h-full pb-14">
            <div className={cn("h-full", mobileTab !== "chat" && "hidden")}>{chat}</div>
            <div className={cn("h-full", mobileTab !== "code" && "hidden")}>{code}</div>
            <div className={cn("h-full", mobileTab !== "files" && "hidden")}>{context}</div>
            <nav aria-label="Panes" className="fixed inset-x-0 bottom-0 z-20 grid h-14 grid-cols-3 border-t border-border bg-background">
              {([["chat", "Chat", MessagesSquare], ["code", "Code", Code2], ["files", "Files", FolderTree]] as [MobileTab, string, typeof Code2][]).map(([key, label, Icon]) => (
                <button key={key} onClick={() => setMobileTab(key)} aria-current={mobileTab === key} className={cn("flex flex-col items-center justify-center gap-0.5 text-xs", mobileTab === key ? "text-primary" : "text-muted-foreground")}>
                  <Icon className="h-4 w-4" /> {label}
                </button>
              ))}
            </nav>
          </div>
        )}
      </main>
      {tree ? <QuickJump open={jumpOpen} onOpenChange={setJumpOpen} snapshotId={snapshotId} tree={tree} /> : null}
    </div>
  );
}
