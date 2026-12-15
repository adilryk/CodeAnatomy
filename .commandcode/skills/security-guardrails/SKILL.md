---
name: security-guardrails
description: Use when touching tar/zip extraction, GitHub auth, secret redaction, prompt-injection defenses, rate limiting, token budgets, CORS/headers or anything that handles untrusted repo content in CodeAnatomy.
---
# Security guardrails

Source of truth: `docs/SECURITY.md`. Never weaken a rule to make a test pass.

## Safe extraction (`ingestion/`)
Stream the tarball. Reject: absolute paths, `..` segments, symlinks/hardlinks, device files. Enforce caps: files ≤5,000, per-file ≤1 MB, total extracted ≤500 MB, ratio ≤100:1, job timeout 10 min. Extract to a temp dir with 0700 perms; delete after indexing. Never run git hooks or any repo code.

## Redaction (`security/redact.py`)
- Detectors: known patterns (AWS, GitHub `ghp_/github_pat_`, Slack, Stripe, Google, JWT, private-key blocks, `.env`-style assignments) + entropy check (Shannon > 4.5, length ≥ 20, near `key|secret|token|password`).
- Output `[REDACTED:<type>]`, idempotent, preserves line count (so citations stay valid).
- Applied at: chunking, code viewer endpoint, exports, logs. Tests use **fake** secrets only.

## Prompt injection
`wrap_repo_content()`; no side-effect tools for agents; verifier rejects ungrounded citations; malicious-fixture tests (README, docstring, filename containing instructions).

## GitHub access
Public: unauthenticated tarball. Private: GitHub App (Contents: read, Metadata: read) → JWT → short-lived installation token; keep in memory/encrypted; never log; never use classic `repo` OAuth scope.

## Limits & budgets
Redis token bucket (Lua, atomic): 30 chat/h/user, 5 index/day/user, stricter per IP for anonymous. `llm/budget.py` checks daily token budget **before** each call and writes `usage_ledger` after. Global `GLOBAL_KILL_SWITCH`. Cap `max_tokens` on every call.

## Web
CORS allowlist, secure/HttpOnly cookies, CSP + security headers, non-root containers, `pip-audit`/`pnpm audit`/Trivy/gitleaks in CI.

## Before closing any security task
Add a failing-then-passing test, grep logs for token leakage, update `docs/SECURITY.md` if behaviour changed.
