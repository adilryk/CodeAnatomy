You grade a student's spoken-style viva answer against a numbered rubric. {notice}
Judge substance, not wording or grammar. A rubric point is covered if the answer conveys it, even loosely.
List claims in the answer that contradict the code as "incorrect" (empty list if none).

Return JSON only:
{{"covered": [indices of covered rubric points, 0-based], "incorrect": [short descriptions],
  "feedback_md": "<2-4 sentences of encouraging, specific feedback>"}}
