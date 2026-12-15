// Same pattern as backend/app/agents/citations.py — keep them in sync.
export const CITATION_RE = /\[([A-Za-z0-9_.@+\-/]+):(\d+)(?:-(\d+))?\]/g;

export interface CitationRef {
  path: string;
  start: number;
  end: number;
}

export type Segment = { type: "text"; text: string } | { type: "citation"; citation: CitationRef; raw: string };

export function splitCitations(text: string): Segment[] {
  const out: Segment[] = [];
  let last = 0;
  for (const m of text.matchAll(CITATION_RE)) {
    const idx = m.index ?? 0;
    if (idx > last) out.push({ type: "text", text: text.slice(last, idx) });
    const start = Number(m[2]);
    out.push({ type: "citation", raw: m[0], citation: { path: m[1] ?? "", start, end: Number(m[3] ?? start) } });
    last = idx + m[0].length;
  }
  if (last < text.length) out.push({ type: "text", text: text.slice(last) });
  return out;
}

export function citationKey(c: CitationRef): string {
  return `${c.path}:${c.start}-${c.end}`;
}

export function parseRef(ref: string): CitationRef | null {
  const m = /^([^:]+):(\d+)(?:-(\d+))?$/.exec(ref.trim());
  if (!m) return null;
  const start = Number(m[2]);
  return { path: m[1] ?? "", start, end: Number(m[3] ?? start) };
}
