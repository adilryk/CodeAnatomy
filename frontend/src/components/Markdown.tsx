"use client";

import ReactMarkdown, { defaultUrlTransform } from "react-markdown";
import remarkGfm from "remark-gfm";
import { CITATION_RE, citationKey, type CitationRef } from "@/lib/citations";
import { CitationChip } from "./CitationChip";

const CITE = "cite:";

/** Turn `[path:1-9]` into markdown links with a private scheme, rendered as chips. */
export function linkifyCitations(md: string): string {
  return md.replace(CITATION_RE, (_m, path: string, s: string, e?: string) => `[${path}:${s}-${e ?? s}](${CITE}${encodeURIComponent(`${path}:${s}-${e ?? s}`)})`);
}

function parseHref(href: string): CitationRef | null {
  const raw = decodeURIComponent(href.slice(CITE.length));
  const m = /^(.+):(\d+)-(\d+)$/.exec(raw);
  return m ? { path: m[1] ?? "", start: Number(m[2]), end: Number(m[3]) } : null;
}

export function Markdown({ text, invalid = [], citationHref }: { text: string; invalid?: CitationRef[]; citationHref?: (c: CitationRef) => string }) {
  const bad = new Set(invalid.map(citationKey));
  return (
    <div className="prose-cv break-words">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        urlTransform={(url) => (url.startsWith(CITE) ? url : defaultUrlTransform(url))}
        components={{
          a: ({ href, children }) => {
            if (href?.startsWith(CITE)) {
              const c = parseHref(href);
              if (c) return <CitationChip citation={c} invalid={bad.has(citationKey(c))} href={citationHref?.(c)} />;
            }
            return (
              <a href={href} target="_blank" rel="noopener noreferrer nofollow">
                {children}
              </a>
            );
          },
          img: () => null, // never load remote images from model output
        }}
      >
        {linkifyCitations(text)}
      </ReactMarkdown>
    </div>
  );
}
