# VIVA / EXAMINER MODE

## Goal
Simulate a university viva on the user's own repo and produce a personal study guide.

## Question generation (`examiner` node)
Inputs: repo summary, top-N symbols by centrality (call-graph degree), architecture facts, dependencies, tests.
Categories (tag every question):
1. **What/How** — "Walk me through what happens when X is called."
2. **Why / design decisions** — "Why did you choose FastAPI/SQLite/this algorithm over alternatives?"
3. **Trade-offs & limits** — scalability, complexity, failure modes
4. **Edge cases & bugs** — "What happens if input is empty / API times out?"
5. **Extension** — "How would you add feature Y?"
6. **Testing & security**
7. **Ownership probes** — "Which part was hardest and why?"
Difficulty: `basic | standard | hard`. Each question stores `expected_points[]` (3–5 rubric items) and the citing code refs.

## Grading (`grader` node)
Rubric score 0–100 = % of expected points covered; feedback lists covered / missed / incorrect claims and a model answer. Never penalise wording, only substance.

## Weak-spot tracking
Aggregate scores by category and by module → report "Revise these files first" with links.

## Exports
- **Study guide `.md`**: repo overview, architecture diagram (Mermaid), per-module explanations, key flows (traces), glossary, likely Q&A with model answers
- **Viva report `.md`**: questions, user answers, scores, feedback, weak spots
- **Anki `.csv`**: front=question, back=model answer + citations
- Exports must contain no redacted secrets and include commit SHA + generation date

## Ethics note (put in README)
Tool is for understanding your own code; users remain responsible for academic integrity policies.
