"use client";

import * as DialogPrimitive from "@radix-ui/react-dialog";
import { useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import type { SymbolInfo, TreeEntry } from "@/lib/schemas";
import { useWorkspace } from "@/lib/store";
import { cn } from "@/lib/utils";

type Item = { kind: "file"; path: string } | { kind: "symbol"; s: SymbolInfo };

export function QuickJump({ open, onOpenChange, snapshotId, tree }: { open: boolean; onOpenChange: (o: boolean) => void; snapshotId: string; tree: TreeEntry[] }) {
  const [q, setQ] = useState("");
  const [symbols, setSymbols] = useState<SymbolInfo[]>([]);
  const [active, setActive] = useState(0);
  const openFile = useWorkspace((s) => s.openFile);
  const openCitation = useWorkspace((s) => s.openCitation);

  useEffect(() => {
    if (!open || q.length < 2) {
      setSymbols([]);
      return;
    }
    const t = setTimeout(() => void api.symbols(snapshotId, q).then((r) => setSymbols(r.slice(0, 8))).catch(() => {}), 150);
    return () => clearTimeout(t);
  }, [q, open, snapshotId]);

  const items: Item[] = useMemo(() => {
    const ql = q.toLowerCase();
    const files = tree.filter((f) => !ql || f.path.toLowerCase().includes(ql)).slice(0, 8).map((f) => ({ kind: "file" as const, path: f.path }));
    return [...symbols.map((s) => ({ kind: "symbol" as const, s })), ...files];
  }, [q, symbols, tree]);

  const choose = (it: Item | undefined) => {
    if (!it) return;
    if (it.kind === "file") openFile(it.path);
    else openCitation({ path: it.s.path, start: it.s.start_line, end: it.s.end_line });
    onOpenChange(false);
    setQ("");
  };

  return (
    <DialogPrimitive.Root open={open} onOpenChange={onOpenChange}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-40 bg-black/40" />
        <DialogPrimitive.Content className="fixed left-1/2 top-24 z-50 w-[calc(100%-2rem)] max-w-lg -translate-x-1/2 rounded-lg border border-border bg-card shadow-2xl">
          <DialogPrimitive.Title className="sr-only">Jump to file or symbol</DialogPrimitive.Title>
          <input
            autoFocus
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setActive(0);
            }}
            onKeyDown={(e) => {
              if (e.key === "ArrowDown") setActive((a) => Math.min(items.length - 1, a + 1));
              else if (e.key === "ArrowUp") setActive((a) => Math.max(0, a - 1));
              else if (e.key === "Enter") choose(items[active]);
            }}
            placeholder="Jump to a file or symbol…"
            aria-label="Jump to a file or symbol"
            className="w-full border-b border-border bg-transparent px-4 py-3 text-sm outline-none"
          />
          <ul role="listbox" className="max-h-80 overflow-auto p-1">
            {items.map((it, i) => (
              <li key={it.kind === "file" ? `f-${it.path}` : `s-${it.s.id}`} role="option" aria-selected={i === active}>
                <button type="button" onMouseEnter={() => setActive(i)} onClick={() => choose(it)} className={cn("flex w-full items-center gap-2 rounded px-3 py-1.5 text-left text-sm", i === active && "bg-muted")}>
                  <span className="w-12 shrink-0 text-[10px] uppercase text-muted-foreground">{it.kind === "file" ? "file" : it.s.kind}</span>
                  <span className="truncate font-mono text-xs">{it.kind === "file" ? it.path : it.s.qualified_name}</span>
                </button>
              </li>
            ))}
            {!items.length ? <li className="px-3 py-2 text-sm text-muted-foreground">No matches</li> : null}
          </ul>
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}
