---
name: nextjs-frontend
description: Use when building the CodeAnatomy Next.js UI - three-pane layout, chat streaming, Monaco code viewer with citation jump, trace view, viva pages, auth and frontend tests.
---
# Next.js frontend

## Stack
Interaction spec: `docs/UX_FLOWS.md` (flows, states, shortcuts, acceptance tests).
Next.js 15 App Router, TypeScript strict, Tailwind, shadcn/ui, `react-resizable-panels`, `@monaco-editor/react` (dynamic import, `ssr: false`), Zustand for pane state, `zod` for API responses, Auth.js.

## Layout
`ContextPane` (file tree, repo summary, symbol search) | `ChatPane` (messages, input, level toggle) | `CodePane` (Monaco read-only). Resizable, collapsible on mobile into tabs.

## Key behaviours
- **Citation jump:** parse `[path:start-end]` in streamed markdown (same regex as backend `citations.py`) → render `CitationChip`; click sets `{path,start,end}` in the store → CodePane loads file, `revealLineInCenter`, highlights range via decorations.
- **Streaming:** POST + `fetch` with `ReadableStream` parser (EventSource can't POST). Handle `token`, `citation`, `trace_step`, `done`, `error`; support abort.
- **Trace view:** stepper + mini graph; unresolved calls shown with a dashed "unresolved" badge.
- Index progress: poll `/snapshots/{id}` every 2 s with backoff; show stage + %.
- Show daily token usage from `/usage`; friendly messages for `rate_limited` / `budget_exceeded`.

## Quality bar
Server components by default; client components only for interactivity. Validate every API response with zod. Loading/empty/error states for every pane. Keyboard accessible, ARIA labels, dark mode. Never expose API keys or tokens to the client.

## Tests
Vitest + Testing Library for CitationChip parsing, SSE parser (feed chunked fixtures), store logic. Playwright e2e: paste URL → wait ready → ask → click citation → viva question.
