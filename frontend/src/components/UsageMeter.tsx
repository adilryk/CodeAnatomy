"use client";

import Link from "next/link";
import type { Usage } from "@/lib/schemas";
import { useApiKey } from "@/lib/store";
import { cn, formatNumber } from "@/lib/utils";

export function UsageMeter({ usage }: { usage: Usage | null }) {
  const byok = useApiKey((s) => Boolean(s.apiKey));
  if (byok) return <Link href="/settings" className="text-xs text-success">Using your API key</Link>;
  if (!usage) return null;
  if (usage.offline_mode) {
    return (
      <Link href="/settings" className="hidden whitespace-nowrap text-xs text-muted-foreground hover:underline sm:inline" title="No LLM key is configured on the server: answers are extracted from the code index.">
        Offline mode
      </Link>
    );
  }
  const pct = usage.budget ? Math.min(100, Math.round((usage.used / usage.budget) * 100)) : 0;
  return (
    <Link href="/settings" className="flex items-center gap-2 text-xs" title={`${formatNumber(usage.used)} of ${formatNumber(usage.budget)} tokens used today`}>
      <span className="hidden text-muted-foreground sm:inline">Today</span>
      <span role="meter" aria-label="Daily token usage" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} className="h-1.5 w-20 overflow-hidden rounded-full bg-muted">
        <span className={cn("block h-full rounded-full", pct >= 100 ? "bg-destructive" : pct >= 80 ? "bg-warning" : "bg-primary")} style={{ width: `${pct}%` }} />
      </span>
      <span className={cn(pct >= 80 && "font-medium text-warning")}>{pct}%</span>
    </Link>
  );
}
