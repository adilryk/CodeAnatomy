"use client";

import { Search, Workflow } from "lucide-react";
import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { SymbolInfo, TreeEntry } from "@/lib/schemas";
import { useWorkspace } from "@/lib/store";
import { FileTree } from "../FileTree";
import { Markdown } from "../Markdown";
import { Badge } from "../ui/badge";
import { Button } from "../ui/button";
import { Input } from "../ui/input";
import { PaneState, Skeleton } from "../ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../ui/tabs";

interface Props {
  snapshotId: string;
  tree: TreeEntry[] | null;
  treeError: string | null;
  summary: string | null;
  onRetry: () => void;
}

export function ContextPane({ snapshotId, tree, treeError, summary, onRetry }: Props) {
  const [filter, setFilter] = useState("");
  return (
    <section aria-label="Context" className="flex h-full min-h-0 flex-col" tabIndex={-1} id="pane-context">
      <Tabs defaultValue="files" className="flex min-h-0 flex-1 flex-col">
        <div className="border-b border-border px-2 py-1.5">
          <TabsList className="w-full">
            <TabsTrigger value="files" className="flex-1">Files</TabsTrigger>
            <TabsTrigger value="overview" className="flex-1">Overview</TabsTrigger>
            <TabsTrigger value="symbols" className="flex-1">Symbols</TabsTrigger>
          </TabsList>
        </div>
        <TabsContent value="files" className="flex min-h-0 flex-1 flex-col data-[state=inactive]:hidden">
          <div className="p-2">
            <Input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Filter files…" aria-label="Filter files" className="h-8" />
          </div>
          <div className="min-h-0 flex-1 overflow-auto">
            {treeError ? (
              <PaneState title="Couldn't load files" action={<Button size="sm" variant="outline" onClick={onRetry}>Retry</Button>}>{treeError}</PaneState>
            ) : tree ? (
              <FileTree entries={tree} filter={filter} />
            ) : (
              <div className="space-y-2 p-3">{Array.from({ length: 10 }, (_, i) => <Skeleton key={i} className="h-4" />)}</div>
            )}
          </div>
        </TabsContent>
        <TabsContent value="overview" className="min-h-0 flex-1 overflow-auto p-3 data-[state=inactive]:hidden">
          {summary === null ? (
            <div className="space-y-2">{Array.from({ length: 8 }, (_, i) => <Skeleton key={i} className="h-4" />)}</div>
          ) : summary ? (
            <Markdown text={summary} />
          ) : (
            <PaneState title="No overview yet">Ask “Give me an overview of this repository” in the chat.</PaneState>
          )}
        </TabsContent>
        <TabsContent value="symbols" className="flex min-h-0 flex-1 flex-col data-[state=inactive]:hidden">
          <SymbolSearch snapshotId={snapshotId} />
        </TabsContent>
      </Tabs>
    </section>
  );
}

function SymbolSearch({ snapshotId }: { snapshotId: string }) {
  const [q, setQ] = useState("");
  const [items, setItems] = useState<SymbolInfo[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const openCitation = useWorkspace((s) => s.openCitation);
  const ask = useWorkspace((s) => s.ask);

  useEffect(() => {
    let cancelled = false;
    const t = setTimeout(async () => {
      try {
        const res = await api.symbols(snapshotId, q);
        if (!cancelled) {
          setItems(res);
          setError(null);
        }
      } catch (e) {
        if (!cancelled) setError(e instanceof ApiError ? e.message : "Search failed.");
      }
    }, 200);
    return () => {
      cancelled = true;
      clearTimeout(t);
    };
  }, [q, snapshotId]);

  return (
    <>
      <div className="relative p-2">
        <Search className="pointer-events-none absolute left-4 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" />
        <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search functions and classes…" aria-label="Search symbols" className="h-8 pl-7" />
      </div>
      <div className="min-h-0 flex-1 overflow-auto">
        {error ? <PaneState title="Search failed">{error}</PaneState> : null}
        {!items && !error ? <div className="space-y-2 p-3">{Array.from({ length: 6 }, (_, i) => <Skeleton key={i} className="h-8" />)}</div> : null}
        {items && !items.length ? <PaneState title="No symbols found">Try a shorter name.</PaneState> : null}
        <ul className="divide-y divide-border">
          {items?.map((s) => (
            <li key={s.id} className="group flex items-start gap-2 px-3 py-2 hover:bg-muted/60">
              <button type="button" className="min-w-0 flex-1 text-left" onClick={() => openCitation({ path: s.path, start: s.start_line, end: s.end_line })}>
                <span className="flex items-center gap-1.5">
                  <Badge variant="outline" className="px-1 py-0 text-[10px]">{s.kind}</Badge>
                  <span className="truncate font-mono text-xs font-medium">{s.name}</span>
                </span>
                <span className="mt-0.5 block truncate text-[11px] text-muted-foreground">
                  {s.path}:{s.start_line} · {s.callers} callers · {s.callees} callees
                </span>
              </button>
              {s.kind !== "class" ? (
                <Button
                  size="icon"
                  variant="ghost"
                  className="h-7 w-7 opacity-0 group-hover:opacity-100 focus:opacity-100"
                  aria-label={`Trace ${s.qualified_name}`}
                  title="Trace from here"
                  onClick={() => ask(`What happens when \`${s.qualified_name}\` is called? Trace it.`)}
                >
                  <Workflow className="h-3.5 w-3.5" />
                </Button>
              ) : null}
            </li>
          ))}
        </ul>
      </div>
    </>
  );
}
