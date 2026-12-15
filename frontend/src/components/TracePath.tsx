"use client";

import { ArrowDownRight, CircleDashed } from "lucide-react";
import { useState } from "react";
import type { TraceStep } from "@/lib/schemas";
import { useWorkspace } from "@/lib/store";
import { Badge } from "./ui/badge";

const COLLAPSED = 8;

/** Stepper (1 → 2 → 3 …) with an indented mini call graph; click a step to jump to its code. */
export function TracePath({ steps }: { steps: TraceStep[] }) {
  const openCitation = useWorkspace((s) => s.openCitation);
  const [expanded, setExpanded] = useState(false);
  if (!steps.length) return null;
  const shown = expanded ? steps : steps.slice(0, COLLAPSED);
  return (
    <nav aria-label="Execution path" className="my-2 rounded-md border border-border bg-card/60 p-2" data-testid="trace-path">
      <p className="mb-1 px-1 text-xs font-medium text-muted-foreground">Execution path · {steps.length} steps</p>
      <ol className="space-y-0.5">
        {shown.map((s) => (
          <li key={`${s.step}-${s.symbol_id}`} style={{ paddingLeft: `${Math.min(s.depth, 6) * 14}px` }}>
            <button
              type="button"
              onClick={() => openCitation({ path: s.file, start: s.start, end: s.end })}
              className="group flex w-full items-start gap-2 rounded px-1.5 py-1 text-left hover:bg-muted"
              aria-label={`Step ${s.step}: ${s.qualified_name} in ${s.file} lines ${s.start} to ${s.end}`}
            >
              <span className="mt-px flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-accent/15 text-[10px] font-semibold text-accent">
                {s.step}
              </span>
              <span className="min-w-0 flex-1">
                <span className="flex items-center gap-1 font-mono text-xs">
                  {s.depth > 0 ? <ArrowDownRight className="h-3 w-3 text-muted-foreground" /> : null}
                  <span className="truncate font-medium group-hover:text-primary">{s.symbol}</span>
                  <span className="truncate text-muted-foreground">
                    {s.file}:{s.start}
                  </span>
                </span>
                {s.unresolved.length ? (
                  <span className="mt-0.5 flex flex-wrap gap-1">
                    {s.unresolved.slice(0, 3).map((u) => (
                      <Badge key={u} variant="dashed" className="gap-1 font-mono text-[10px]" title="Static analysis couldn't resolve this call (external library or dynamic dispatch)">
                        <CircleDashed className="h-2.5 w-2.5" /> {u}
                      </Badge>
                    ))}
                    {s.unresolved.length > 3 ? <span className="text-[10px] text-muted-foreground">+{s.unresolved.length - 3} unresolved</span> : null}
                  </span>
                ) : null}
              </span>
            </button>
          </li>
        ))}
      </ol>
      {steps.length > COLLAPSED ? (
        <button type="button" onClick={() => setExpanded((e) => !e)} className="mt-1 px-1.5 text-xs text-primary hover:underline" aria-expanded={expanded}>
          {expanded ? "Show fewer steps" : `Show all ${steps.length} steps`}
        </button>
      ) : null}
    </nav>
  );
}
