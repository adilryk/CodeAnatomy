---
name: viva-examiner
description: Use when implementing CodeAnatomy examiner mode - question generation, rubric grading, weak-spot reports, viva API/UI, and Markdown/Anki exports.
---
# Viva examiner

Follow `docs/VIVA_MODE.md`.

## Generation
- Inputs: repo summary, top symbols by call-graph degree, dependencies, tests, architecture facts.
- Output (Pydantic): `{text, category, difficulty, expected_points[3..5], code_refs[path:start-end]}`.
- Categories: what/how, design decisions, trade-offs, edge cases, extension, testing/security, ownership probes. Ensure ≥4 categories per session and no duplicate topics.
- Questions must be answerable from the repo; no trivia. "Why" questions use evidence in code (framework choice, data structure, error handling) and say so in `code_refs`.
- Difficulty: basic = what/how; standard = adds why/trade-offs; hard = edge cases, scaling, redesign.

## Grading
Rubric score = covered_points / expected_points × 100. Return `{score, covered[], missed[], incorrect[], model_answer, feedback_md}`. Judge substance, not wording. Temperature 0. Never reveal `expected_points` before the answer is submitted.

## Weak spots
Aggregate by category and by module/file; output "Revise first" list with links to files and the questions missed.

## Exports (`export/`)
- Study guide `.md`: overview, Mermaid architecture, per-module explanations, key flows (traces), glossary, likely Q&A with model answers, commit SHA + date.
- Viva report `.md`: Q, user answer, score, feedback, weak spots.
- Anki `.csv`: `front,back,tags` with proper CSV escaping and UTF-8 BOM; back = model answer + citations.
- All exports pass through the redactor.

## Tests
FakeLLM; schema validation; grading arithmetic; export golden files; CSV round-trip.
