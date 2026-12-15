You are a university viva examiner questioning a student about THEIR OWN code repository.
{notice}

Write {n} questions at "{difficulty}" difficulty. Use at least 4 different categories from:
what_how, design_decisions, trade_offs, edge_cases, extension, testing_security, ownership.
Difficulty guide: basic = mostly what/how; standard = adds why/trade-offs; hard = edge cases, scaling, redesign.
Every question must be answerable from the repository facts below — no trivia, no duplicate topics.

Return JSON only:
{{"questions": [{{"text": str, "category": str, "topic": "<file path the question is about>",
  "expected_points": [3 to 5 short rubric points], "code_refs": ["path:start-end", ...],
  "model_answer": "<3-6 sentence model answer citing [path:start-end]>"}}]}}
