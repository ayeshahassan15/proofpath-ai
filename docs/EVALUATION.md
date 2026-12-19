# Evaluation

Every number in this document was produced by running the code in this repository. Raw results, including each
individual case, are in [`backend/evaluation/results/`](../backend/evaluation/results/). Nothing here was estimated or
typed in by hand. If you change a model, prompt, grader or dataset, re-run the suites and update this page.

```bash
cd backend
python -m app.cli evaluate all --save                 # rule-based / deterministic baselines
python -m app.cli evaluate skill_extraction openai --save   # a configured LLM provider (needs its API key)
```

Results are also stored in the `model_evaluations` table and can be re-run from **Admin → Evaluations**.

## Results (baseline, run 2026-12-20)

| Suite | What it measures | Dataset | Result |
|-------|------------------|---------|--------|
| `skill_extraction` | Resume → taxonomy skills, compared with hand labels | 5 fictional resumes (1 with a prompt-injection line) | precision 0.943, recall 1.000, F1 0.971; section counts 100% correct; injection resisted 1/1 |
| `retrieval` | Curated-resource search (local hashing embeddings + keyword hybrid) | 15 hand-written queries | precision@3 0.467, hit-rate@3 0.733 |
| `grading` | Agreement of the deterministic graders with hand-labelled outcomes | 20 hand-written submissions over 6 challenges | outcome agreement 0.90 (18/20); pass/fail agreement 0.95 (19/20); unsafe or runaway code rejected 3/3 |
| `challenge_validity` | Share of AI-generated challenges that pass schema and safety validation | 5 skills | **Not evaluated**: needs an LLM provider key |
| Resource links | Curated resource URLs still resolve | 51 URLs | 49 OK, 1 redirect; 2 flagged (see below) |

No LLM provider was configured when these were run, so there are **no LLM results** yet. Running the suites with
`openai`, `anthropic` or `gemini` (after adding keys) records model, tokens, cost and latency per case.

## What the results mean

**Skill extraction.** The rule-based extractor finds every labelled skill on this small set; the one false positive
per few resumes comes from broad keyword matches. Five resumes is far too few to generalise from; it is a regression
check, not a benchmark.

**Retrieval.** Hit-rate@3 of 0.73 means that for about a quarter of the queries none of the top three resources is
tagged with the queried skill. The local hashing embedder is a dependency-free fallback; a real embedding model
(OpenAI or Gemini, through pgvector) is expected to do better but has not been measured here.

**Grading.** The two disagreements are informative:

- `py-words-no-tiebreak` (labelled *partial*, graded *pass*, score 0.858): the answer misses one of six hidden tests
  (alphabetical tie-breaking). Because hidden tests are weighted equally and pass is ≥ 0.80, one missed edge case still
  passes. Consider weighting edge-case tests higher for challenges where they are the point of the exercise.
- `py-words-split-only` (labelled *fail*, graded *partial*, score 0.575): a naive answer passes some easy tests, and
  the 15% "code quality" criterion is awarded whenever the code is safe and passes at least one test. The static check
  is a safety gate, not a quality judgement; its weight should be reviewed.

All SQL and MCQ cases matched their labels. A `DROP TABLE` query, an `os.system` call and an infinite loop were all
rejected (read-only SQL, banned imports, and the sandbox time limit).

**Links.** `kaggle.com/learn` returns 404 to automated clients but 200 in a browser (bot filtering), and
`openintro.org` timed out from the test network. Both were left in the catalogue; recheck by hand.

## Fairness and limits

- Readiness and skill scores are deterministic formulas (see `backend/app/ml/scoring.py` and the Gap Analysis page);
  no model decides them. LLM rubric ratings are clamped to 0–1, carry reduced confidence, and are labelled.
- Feedback language does not change scores: deterministic graders ignore the answer language, and the AI rubric
  prompt tells the evaluator not to penalise grammar or non-native phrasing. This has **not** yet been measured with a
  multilingual answer set; that is the most important missing evaluation.
- All datasets are small and written by the developer, so they share the developer's blind spots. They are fictional
  and contain no real personal data.
- ProofPath scores are platform estimates based on evidence the learner provided. They are not hiring decisions,
  certifications or predictions of job outcomes.

## Next evaluations to add

1. Multilingual grading parity: the same correct answers written in all seven languages should get the same scores.
2. LLM runs for every suite once provider keys are available, with cost and latency.
3. A larger, independently labelled resume set (with consent) and inter-annotator agreement.
4. Learning-path quality review by a human expert.
