"use client";

import { ChevronRight, File, Folder } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import type { TreeEntry } from "@/lib/schemas";
import { useWorkspace } from "@/lib/store";
import { ancestors, buildTree, type TreeNode } from "@/lib/tree";
import { cn, formatNumber } from "@/lib/utils";

export function FileTree({ entries, filter }: { entries: TreeEntry[]; filter: string }) {
  const tree = useMemo(() => buildTree(entries.filter((e) => !filter || e.path.toLowerCase().includes(filter.toLowerCase()))), [entries, filter]);
  const activeFile = useWorkspace((s) => s.activeFile);
  const [open, setOpen] = useState<Set<string>>(() => new Set());

  useEffect(() => {
    if (!activeFile) return;
    setOpen((o) => new Set([...o, ...ancestors(activeFile)]));
  }, [activeFile]);

  const toggle = (p: string) => setOpen((o) => {
    const n = new Set(o);
    if (n.has(p)) n.delete(p);
    else n.add(p);
    return n;
  });

  if (!tree.children.length) return <p className="p-3 text-sm text-muted-foreground">No files match “{filter}”.</p>;
  return (
    <ul role="tree" aria-label="Repository files" className="py-1 text-[13px]">
      {tree.children.map((n) => (
        <Node key={n.path} node={n} depth={0} open={open} toggle={toggle} forceOpen={Boolean(filter)} />
      ))}
    </ul>
  );
}

function Node({ node, depth, open, toggle, forceOpen }: { node: TreeNode; depth: number; open: Set<string>; toggle: (p: string) => void; forceOpen: boolean }) {
  const openFile = useWorkspace((s) => s.openFile);
  const activeFile = useWorkspace((s) => s.activeFile);
  const isOpen = forceOpen || open.has(node.path);
  const pad = { paddingLeft: `${depth * 12 + 8}px` };
  if (node.type === "file") {
    const active = activeFile === node.path;
    return (
      <li role="treeitem" aria-selected={active}>
        <button
          type="button"
          style={pad}
          onClick={() => openFile(node.path)}
          className={cn("flex w-full items-center gap-1.5 py-0.5 pr-2 text-left hover:bg-muted", active && "bg-primary/10 font-medium text-primary")}
        >
          <File className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
          <span className="truncate">{node.name}</span>
          <span className="ml-auto shrink-0 text-[10px] text-muted-foreground">{formatNumber(node.loc)}</span>
        </button>
      </li>
    );
  }
  return (
    <li role="treeitem" aria-expanded={isOpen} aria-selected={false}>
      <button type="button" style={pad} onClick={() => toggle(node.path)} className="flex w-full items-center gap-1.5 py-0.5 pr-2 text-left hover:bg-muted">
        <ChevronRight className={cn("h-3.5 w-3.5 shrink-0 transition-transform", isOpen && "rotate-90")} />
        <Folder className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
        <span className="truncate">{node.name}</span>
      </button>
      {isOpen ? (
        <ul role="group">
          {node.children.map((c) => (
            <Node key={c.path} node={c} depth={depth + 1} open={open} toggle={toggle} forceOpen={forceOpen} />
          ))}
        </ul>
      ) : null}
    </li>
  );
}
