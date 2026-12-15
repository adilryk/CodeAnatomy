# UX FLOWS — how the user interacts with CodeAnatomy

Primary users: **Student** (preparing a viva on their own repo) and **Recruiter/visitor** (trying the demo in 60 seconds). Every flow below is an e2e acceptance test (see TESTING.md).

## Route map
`/` landing · `/repo/[id]` workspace (3 panes) · `/viva/[sessionId]` examiner session · `/viva/[sessionId]/report` results · `/settings` usage + BYOK key

## Flow 1 — Start (landing → workspace)
1. User sees one input: "Paste a GitHub repo URL" + button **Analyze**, and a secondary **Try a demo repo**.
2. Client validates URL (`github.com/owner/name[/tree/ref]`). Invalid → inline error, no request.
3. `POST /repos` → progress screen: stages *Fetching → Parsing → Indexing → Summarizing* with % and a cancel link. Show file/symbol counts live.
4. Private repo → "Connect GitHub (read-only)" button → GitHub App install → back to step 3.
5. Ready → redirect to `/repo/[id]` with the repo overview already in the left pane and 4 suggested questions in chat.
Failure states: `repo_too_large` (shows limits), `unsupported_language` (lists supported), `rate_limited` (shows reset time), `budget_exceeded` (shows BYOK option).

## Flow 2 — Workspace
```
┌ header: repo name · commit SHA · [Examiner mode] [Export ▾] · usage meter ┐
├───────────────┬──────────────────────────┬───────────────────────────────┤
│ CONTEXT       │ CHAT                     │ CODE                          │
│ tabs:         │ suggested questions      │ file tabs · breadcrumb        │
│ Files|Overview│ ─────────────────        │ Monaco (read-only)            │
│ |Symbols      │ user / assistant msgs    │ cited lines highlighted       │
│ search box    │ citation chips [a.py:3-9]│ gutter: "Trace from here" ▸   │
│               │ trace stepper            │ selection → "Explain this"    │
│               │ [level: Beginner|Viva]   │                               │
│               │ input ▸ Send             │                               │
└───────────────┴──────────────────────────┴───────────────────────────────┘
```
- **Ask:** type question → streamed answer; citation chips appear inline.
- **Citation click:** opens file in Code pane, scrolls to and highlights range, chip stays active; file tree highlights the file.
- **Explain selection:** select lines in Code pane → floating "Explain this" → sends a question with the selection as context.
- **Trace:** click ▸ on a function in the gutter, or ask "trace login". Chat shows a stepper (1 → 2 → 3 …); clicking a step jumps to its code; unresolved calls show a dashed "unresolved" badge with the raw call text.
- **Level toggle:** *Beginner* (plain analogies) vs *Viva-ready* (precise terms, trade-offs); applies to next answer.
- **Symbols tab:** search functions/classes; click → opens in Code pane; shows callers/callees counts.
- **Low-confidence banner** when the verifier failed twice: "Some citations couldn't be verified" with the failing ones marked.
- **Feedback:** 👍/👎 on each answer (stored for eval).

## Flow 3 — Examiner mode (viva rehearsal)
1. Click **Examiner mode** → modal: difficulty (basic/standard/hard), number of questions (5/10/15), optional focus (module or category).
2. One **question card** at a time: category tag, question, textarea, optional timer toggle, **Submit** / **Skip**. Code refs are hidden until after submit.
3. After submit → **feedback card**: score ring, ✔ covered points, ✖ missed points, ⚠ incorrect claims, model answer, "Show code" chips. **Next** continues.
4. End → **report**: overall score, by-category bars, weak-spot list ("Revise first: `auth/service.py`"), buttons: **Retry weak spots**, **Export report (.md)**, **Anki (.csv)**.
5. "Retry weak spots" starts a new session limited to missed categories/modules.

## Flow 4 — Export
Header **Export ▾**: Study guide (.md) · Viva report (.md, only after a session) · Anki (.csv). Downloads directly; filename `<repo>-<sha7>-study-guide.md`.

## Flow 5 — Limits & settings
Usage meter in header (tokens today / budget). At 80% → warning; at 100% → chat input disabled with "Budget used — resets at HH:MM or add your own API key". `/settings`: BYOK key (kept in memory per session, never stored), sign out, delete my data (removes snapshots, chats, viva sessions).

## States every pane must handle
loading (skeleton) · empty ("Ask something or pick a suggestion") · error (message + Retry) · streaming (stop button) · offline/SSE dropped (auto-retry once, then banner).

## Keyboard & accessibility
`Ctrl/Cmd+K` quick file/symbol jump · `Ctrl/Cmd+Enter` send · `Esc` stop streaming/close modal · `Alt+1/2/3` focus panes. Focus rings, ARIA labels on chips and stepper, color-contrast AA, prefers-reduced-motion respected.

## Responsive
≥1280px: 3 panes. 768–1279px: Context collapses to a drawer. <768px: bottom tabs **Chat | Code | Files**; citation click switches to Code tab.

## Microcopy rules
Plain English, no jargon in errors, always say what to do next. Never show raw stack traces or file paths from the server.

## Acceptance tests (Playwright)
- F1: invalid URL blocked; valid public URL reaches workspace; demo repo works without login.
- F2: ask → streamed answer with ≥1 citation → click chip → correct lines highlighted; trace stepper jumps to code; level toggle changes next answer style.
- F3: 5-question session completes; scores shown; report lists weak spots; exports download valid files.
- F5: budget exhausted → input disabled with message.
