---
name: oss-polish
description: Use for CodeAnatomy's final open-source and recruiter-facing polish - README, demo GIF, badges, CONTRIBUTING, templates, ADRs, changelog, hosted demo, and the CV/viva write-up of the project itself.
---
# OSS polish

## README structure
1. One-line pitch + hero GIF (record with `vhs` or ScreenToGif: paste URL → ask → citation jump → viva question).
2. Badges: CI, license, release, coverage.
3. Features (5 bullets), then **Quickstart** (3 commands, `docker compose up`).
4. Architecture (Mermaid from `ARCHITECTURE.md`) + agent graph diagram.
5. Results table from `eval-harness` (recall@8, citation-valid %, p95 latency, cost/answer).
6. Security section (read-only access, redaction, injection defense, budgets).
7. Roadmap, contributing link, license, academic-integrity note.
Every command in the README must be run once and verified.

## Repo hygiene
`LICENSE` (MIT), `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md` (vulnerability reporting), issue/PR templates, `CHANGELOG.md` (Keep a Changelog), ADRs for each major decision, GitHub topics + description, `good first issue` labels, pinned release `v0.1.0`.

## Demo
`scripts/seed_demo.py` indexes a small public repo at a pinned SHA; demo mode is read-only, no login, strict IP rate limit and tiny token budget. Hosted on a free tier; keep the kill-switch env var documented.

## Self-viva notes (`docs/PROJECT_VIVA_NOTES.md`)
Write the author's own defence sheet: problem, why each tech was chosen vs alternatives (pgvector vs Qdrant, LangGraph vs plain code, Tree-sitter vs regex/LSP), key trade-offs, known limitations (static call graph is best-effort), failure modes, what you'd do next, metrics. Use the tool's own examiner mode on this repo to find gaps.

## CV bullets (template)
- Built an LLM repo analyzer (Next.js, FastAPI, LangGraph, Tree-sitter, pgvector) achieving X% recall@8 and Y% citation-verified answers on Z repos.
- Designed security guardrails: read-only GitHub App access, secret redaction, prompt-injection defenses, per-user token budgets.
- Shipped one-command Docker deployment, CI/CD with security scanning, and an eval regression gate.
Fill X/Y/Z only with measured numbers.
