---
name: eval-harness
description: Use when building or running CodeAnatomy evaluation - golden question sets, retrieval/citation/groundedness metrics, baselines and the CI regression gate.
---
# Eval harness

## Golden set (`backend/tests/eval/golden.jsonl`)
One JSON per line:
```json
{"id":"flask-012","snapshot":"flask_app","question":"What happens when /login is called?","intent":"trace","gold":[{"path":"app/auth.py","start":20,"end":55}],"must_mention":["verify_password","session"]}
```
Write ≥40 per fixture by hand (mix of explain / trace / locate / overview). Later add 2–3 pinned public repos (fixed commit SHA).

## Metrics (`scripts/eval.py`)
- Retrieval: recall@k (k=3,8), MRR — a hit = retrieved chunk overlaps a gold range.
- Citation-valid rate (verifier pass %).
- Groundedness: LLM-judge on a random 20% sample (cheap model, temp 0).
- must_mention coverage (string match).
- Latency p50/p95, tokens and cost per answer.
Output `eval/reports/<date>.md` + `eval/latest.json`.

## Gate
`eval/baseline.json` stores accepted metrics. CI (nightly + on retrieval/agent changes) fails if recall@8 or citation-valid drops >5% absolute, or cost/answer rises >30%. Update the baseline only in a dedicated commit with a note.

## Use for the CV
Keep a table in README: recall@8, citation-valid %, p95 latency, cost/answer, repos evaluated.
