# frontend/AGENTS.md — Next.js app
Read the root `AGENTS.md` and `../docs/UX_FLOWS.md` first; this file adds frontend-specific rules. Skill: `nextjs-frontend`.

## Commands (run from `frontend/`)
```
pnpm install
pnpm dev                 # http://localhost:3000
pnpm lint && pnpm tsc --noEmit
pnpm test                # vitest
pnpm e2e                 # playwright (needs `docker compose up`)
pnpm build
```

## Layout
`src/app` routes (`/`, `/repo/[id]`, `/viva/[sessionId]`, `/api/auth/[...nextauth]`) · `src/components/panes` (ContextPane, ChatPane, CodePane) · `src/components` (CitationChip, TracePath, FileTree, ExaminerCard) · `src/lib` (api.ts, sse.ts, schemas.ts) · `src/hooks`.

## Rules
- TypeScript strict; server components by default; `"use client"` only for interactivity.
- Validate every API response with `zod` (`lib/schemas.ts`); the API contract is `../docs/API_SPEC.md`.
- Chat streaming: POST + fetch ReadableStream (not EventSource). Citations: `[path:start-end]` chips that drive the Monaco pane.
- Monaco loaded with `next/dynamic` (`ssr: false`), read-only.
- Never expose secrets or tokens client-side. The browser calls only `/api/proxy/*`; the route handler adds identity and forwards to server-only `API_URL` (ADR 0003).
- Monaco is self-hosted (`scripts/copy-monaco.mjs` runs on `predev`/`prebuild`).
- Every pane needs loading, empty and error states; keyboard accessible; dark mode.
