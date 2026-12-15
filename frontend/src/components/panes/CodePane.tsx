"use client";

import type { OnMount } from "@monaco-editor/react";
import { MessageSquareText, X } from "lucide-react";
import dynamic from "next/dynamic";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { FileContent, SymbolInfo } from "@/lib/schemas";
import { useWorkspace } from "@/lib/store";
import { cn } from "@/lib/utils";
import { Button } from "../ui/button";
import { PaneState, Skeleton } from "../ui/skeleton";

const Editor = dynamic(
  () =>
    import("@monaco-editor/react").then((m) => {
      m.loader.config({ paths: { vs: "/monaco/vs" } }); // self-hosted (scripts/copy-monaco.mjs)
      return m.default;
    }),
  {
  ssr: false,
    loading: () => <div className="space-y-2 p-4">{Array.from({ length: 14 }, (_, i) => <Skeleton key={i} className="h-3.5" />)}</div>,
  },
);

const MONACO_LANG: Record<string, string> = {
  python: "python", javascript: "javascript", typescript: "typescript", tsx: "typescript", java: "java", go: "go",
  c: "c", cpp: "cpp", markdown: "markdown", json: "json", yaml: "yaml", shell: "shell", html: "html", css: "css",
  sql: "sql", xml: "xml", dockerfile: "dockerfile", ini: "ini", toml: "ini", ruby: "ruby", rust: "rust", php: "php",
  kotlin: "kotlin", swift: "swift", csharp: "csharp",
};

type Monaco = Parameters<OnMount>[1];
type Editor = Parameters<OnMount>[0];

function useDarkMode() {
  const [dark, setDark] = useState(false);
  useEffect(() => {
    const read = () => setDark(document.documentElement.classList.contains("dark"));
    read();
    window.addEventListener("cv-theme", read);
    return () => window.removeEventListener("cv-theme", read);
  }, []);
  return dark;
}

export function CodePane({ snapshotId }: { snapshotId: string }) {
  const { openFiles, activeFile, highlight, openFile, closeFile, ask } = useWorkspace();
  const [files, setFiles] = useState<Record<string, FileContent>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [symbols, setSymbols] = useState<Record<string, SymbolInfo[]>>({});
  const [selection, setSelection] = useState<{ start: number; end: number } | null>(null);
  const editorRef = useRef<Editor | null>(null);
  const monacoRef = useRef<Monaco | null>(null);
  const decorations = useRef<string[]>([]);
  const dark = useDarkMode();
  const [mounted, setMounted] = useState(0);

  const load = useCallback(async (path: string) => {
    setErrors((e) => ({ ...e, [path]: "" }));
    try {
      const [f, syms] = await Promise.all([api.file(snapshotId, path), api.symbols(snapshotId, "", path).catch(() => [])]);
      setFiles((fs) => ({ ...fs, [path]: f }));
      setSymbols((s) => ({ ...s, [path]: syms }));
    } catch (e) {
      setErrors((er) => ({ ...er, [path]: e instanceof ApiError ? e.message : "Couldn't load this file." }));
    }
  }, [snapshotId]);

  useEffect(() => {
    if (activeFile && !files[activeFile] && !errors[activeFile]) void load(activeFile);
  }, [activeFile, files, errors, load]);

  const file = activeFile ? files[activeFile] : undefined;

  // highlight + reveal cited lines; ▸ glyphs on functions for "Trace from here"
  useEffect(() => {
    const editor = editorRef.current;
    const monaco = monacoRef.current;
    if (!editor || !monaco || !file) return;
    const decos = [] as Parameters<Editor["deltaDecorations"]>[1];
    if (highlight && highlight.path === file.path) {
      decos.push({
        range: new monaco.Range(highlight.start, 1, highlight.end, 1),
        options: { isWholeLine: true, className: "cv-cited-line", linesDecorationsClassName: "cv-cited-glyph" },
      });
      editor.revealLinesInCenter(highlight.start, highlight.end);
      editor.setSelection(new monaco.Range(highlight.start, 1, highlight.start, 1));
    }
    for (const s of symbols[file.path] ?? []) {
      if (s.kind === "class") continue;
      decos.push({
        range: new monaco.Range(s.start_line, 1, s.start_line, 1),
        options: { glyphMarginClassName: "cv-trace-glyph", glyphMarginHoverMessage: { value: `Trace from \`${s.name}\`` } },
      });
    }
    decorations.current = editor.deltaDecorations(decorations.current, decos);
  }, [file, highlight, symbols, mounted]);

  const onMount: OnMount = (editor, monaco) => {
    editorRef.current = editor;
    monacoRef.current = monaco;
    editor.onMouseDown((e) => {
      if (e.target.type !== monaco.editor.MouseTargetType.GUTTER_GLYPH_MARGIN) return;
      const line = e.target.position?.lineNumber;
      const path = editor.getModel()?.uri.path.replace(/^\//, "");
      const sym = (symbolsRef.current[path ?? ""] ?? []).find((s) => s.start_line === line && s.kind !== "class");
      if (sym) ask(`What happens when \`${sym.qualified_name}\` is called? Trace it.`);
    });
    editor.onDidChangeCursorSelection((e) => {
      const sel = e.selection;
      setSelection(sel.isEmpty() ? null : { start: sel.startLineNumber, end: sel.endLineNumber });
    });
    setMounted((m) => m + 1); // re-apply decorations once the editor exists
  };
  const symbolsRef = useRef(symbols);
  symbolsRef.current = symbols;

  return (
    <section aria-label="Code" id="pane-code" tabIndex={-1} className="flex h-full min-h-0 flex-col">
      <div role="tablist" aria-label="Open files" className="flex h-9 shrink-0 items-stretch overflow-x-auto border-b border-border bg-muted/40">
        {openFiles.map((p) => (
          <div key={p} className={cn("group flex items-center border-r border-border text-xs", p === activeFile ? "bg-background" : "text-muted-foreground")}>
            <button role="tab" aria-selected={p === activeFile} type="button" onClick={() => openFile(p)} className="max-w-[180px] truncate px-3 py-2 font-mono">
              {p.split("/").pop()}
            </button>
            <button type="button" aria-label={`Close ${p}`} onClick={() => closeFile(p)} className="mr-1 rounded p-0.5 opacity-60 hover:bg-muted hover:opacity-100">
              <X className="h-3 w-3" />
            </button>
          </div>
        ))}
      </div>
      {activeFile ? (
        <div className="flex h-7 shrink-0 items-center gap-1 border-b border-border px-3 font-mono text-[11px] text-muted-foreground" aria-label="Breadcrumb">
          {activeFile.split("/").map((part, i, arr) => (
            <span key={i} className={cn(i === arr.length - 1 && "text-foreground")}>
              {part}
              {i < arr.length - 1 ? <span className="mx-1">/</span> : null}
            </span>
          ))}
          {highlight && highlight.path === activeFile ? <span className="ml-auto text-primary">lines {highlight.start}–{highlight.end}</span> : null}
        </div>
      ) : null}
      <div className="relative min-h-0 flex-1">
        {!activeFile ? (
          <PaneState title="No file open">Click a citation chip, a file in the tree, or a symbol to view code here.</PaneState>
        ) : activeFile && errors[activeFile] ? (
          <PaneState title="Couldn't load this file" action={<Button size="sm" variant="outline" onClick={() => void load(activeFile)}>Retry</Button>}>
            {errors[activeFile]}
          </PaneState>
        ) : !file ? (
          <div className="space-y-2 p-4">{Array.from({ length: 14 }, (_, i) => <Skeleton key={i} className="h-3.5" />)}</div>
        ) : (
          <Editor
            path={file.path}
            value={file.content}
            language={MONACO_LANG[file.language ?? ""] ?? "plaintext"}
            theme={dark ? "vs-dark" : "light"}
            onMount={onMount}
            options={{
              readOnly: true,
              domReadOnly: true,
              minimap: { enabled: false },
              glyphMargin: true,
              fontSize: 13,
              scrollBeyondLastLine: false,
              renderLineHighlight: "none",
              wordWrap: "off",
              automaticLayout: true,
              stickyScroll: { enabled: false },
            }}
          />
        )}
        {selection && file ? (
          <Button
            size="sm"
            className="absolute bottom-4 right-4 z-10 shadow-lg"
            onClick={() => {
              ask(`Explain what this code does: [${file.path}:${selection.start}-${selection.end}]`);
              setSelection(null);
            }}
          >
            <MessageSquareText className="h-4 w-4" /> Explain this
          </Button>
        ) : null}
      </div>
    </section>
  );
}
