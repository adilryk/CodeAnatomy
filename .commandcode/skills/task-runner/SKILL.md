---
name: task-runner
description: Use at the start of every CodeAnatomy work session to pick, plan, implement, verify and close exactly one task from docs/TASKS.md. Also use when a task fails twice or the user says "next task".
---
# Task runner

## Loop
1. Read `AGENTS.md`, then the phase in `docs/MASTERPLAN.md`, then `docs/TASKS.md`. Select the **first unchecked task**. Never skip ahead or batch tasks.
2. Read only the docs mapped below for that task. Use `grep`/targeted reads; never dump the whole repo into context.
3. Plan in ≤10 lines: files to create/change, tests to write, risks. If >3 files change, use plan mode and wait for approval.
4. Write tests first for logic (parser, retrieval, tracer, redactor, limiter, verifier, budget).
5. Implement the smallest change that passes. No unrelated refactors, no new dependencies without a one-line justification.
6. Run `make lint && make test`. Fix failures.
7. **Two-strike rule:** if the same failure survives two fix attempts, STOP. Append to `docs/OPEN_QUESTIONS.md`: error, what was tried, suspected cause. Tell the user to switch to a stronger model with `/model` for this task only.
8. Tick the box in `docs/TASKS.md`, update docs if behaviour/API changed, commit (`feat(scope): msg`).
9. Report: task id, files changed, test results, next task id. Then stop.

## Doc map
| Task area | Read |
|---|---|
| Parser, call graph | `ARCHITECTURE.md` + skill `tree-sitter-parsing` |
| Chunks, embeddings, search | skill `hybrid-retrieval` |
| Agents, prompts, verifier | `AGENT_GRAPH.md` + skill `langgraph-agents` |
| Endpoints, jobs, DB | `API_SPEC.md` + skill `fastapi-backend` |
| UI | `UX_FLOWS.md` + skill `nextjs-frontend` |
| Redaction, limits, auth | `SECURITY.md` + skill `security-guardrails` |
| Viva, exports | `VIVA_MODE.md` + skill `viva-examiner` |
| Eval, CI | `TESTING.md` + skills `eval-harness`, `docker-ci-release` |
| README, release | skill `oss-polish` |

## Context hygiene (saves credits)
- Don't paste logs >50 lines; show the failing assertion and 10 lines around it.
- Don't re-read files you just wrote. Don't open lockfiles or generated code.
- Keep each session to one task; start a fresh session for the next.
