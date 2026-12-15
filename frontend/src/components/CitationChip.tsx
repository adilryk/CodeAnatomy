"use client";

import { FileCode2, TriangleAlert } from "lucide-react";
import Link from "next/link";
import { citationKey, type CitationRef } from "@/lib/citations";
import { useWorkspace } from "@/lib/store";
import { cn } from "@/lib/utils";

export function CitationChip({ citation, invalid = false, href }: { citation: CitationRef; invalid?: boolean; href?: string }) {
  const openCitation = useWorkspace((s) => s.openCitation);
  const active = useWorkspace((s) => (s.highlight ? citationKey(s.highlight) === citationKey(citation) : false));
  const file = citation.path.split("/").pop() ?? citation.path;
  const range = citation.start === citation.end ? `${citation.start}` : `${citation.start}-${citation.end}`;
  if (href) {
    return (
      <Link href={href} className="mx-0.5 inline-flex items-center gap-1 rounded border border-primary/30 bg-primary/5 px-1.5 py-px font-mono text-[11px] text-primary hover:bg-primary/15">
        <FileCode2 className="h-3 w-3" /> {file}:{range}
      </Link>
    );
  }
  return (
    <button
      type="button"
      onClick={() => openCitation(citation)}
      title={invalid ? `Could not be verified: ${citation.path}:${range}` : `Open ${citation.path} lines ${range}`}
      aria-label={`${invalid ? "Unverified citation" : "Citation"}: ${citation.path}, lines ${range}`}
      aria-pressed={active}
      data-testid="citation-chip"
      className={cn(
        "mx-0.5 inline-flex max-w-[220px] items-center gap-1 rounded border px-1.5 py-px align-baseline font-mono text-[11px] leading-4 transition-colors",
        invalid
          ? "border-dashed border-warning/70 text-warning hover:bg-warning/10"
          : active
            ? "border-primary bg-primary text-primary-foreground"
            : "border-primary/30 bg-primary/5 text-primary hover:bg-primary/15",
      )}
    >
      {invalid ? <TriangleAlert className="h-3 w-3 shrink-0" /> : <FileCode2 className="h-3 w-3 shrink-0" />}
      <span className="truncate">{file}</span>
      <span className="opacity-80">:{range}</span>
    </button>
  );
}
