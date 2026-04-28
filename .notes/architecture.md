# Architecture

The system has 4 modules, each with a single responsibility:

```
┌─────────────────────────────────────────────────────────────┐
│                        main.py                              │
│              (CLI parsing, wiring everything)                │
└──────────────────────────┬──────────────────────────────────┘
                           │ calls
                           ▼
┌─────────────────────────────────────────────────────────────┐
│                       runner.py                             │
│            (loads dataset, calls Claude API,                │
│             orchestrates the eval loop)                     │
└──────────┬──────────────────────────────────────┬───────────┘
           │ loads                                │ passes each
           ▼                                      │ (response, expected)
┌─────────────────────┐                           ▼
│  datasets/          │              ┌────────────────────────────┐
│  factual_qa.json    │              │         grader.py          │
│  (questions +       │              │  (scores model output via  │
│   expected answers) │              │   exact_match / contains / │
│                     │              │   llm_as_judge)            │
└─────────────────────┘              └────────────────────────────┘
                                                  │
                               results flow back to runner
                                                  │
                                                  ▼
                                     ┌────────────────────────────┐
                                     │        report.py           │
                                     │  (aggregates scores into   │
                                     │   accuracy, breakdowns,    │
                                     │   failure analysis)        │
                                     └────────────────────────────┘
```

## Key Flow (step by step)

### Step 1: `main.py` — Parse CLI args, kick off the run

```
User runs:  python -m evals.main --model claude-haiku-4-5-20251001 --strategy contains
```

`main.py` parses the 3 inputs — **model**, **dataset path**, **grading strategy** — and calls `run_eval()`. That's all it does. It's just the wiring.

### Step 2: `runner.py` — The eval loop

`run_eval()` does 3 things in sequence:

```
load_dataset()          →  list of 15 EvalQuestion objects
                            (id, category, question, expected_answer, difficulty)

for each question:
    run_single_question()  →  one EvalResult per question

return EvalRun            →  bag of all results + metadata
```

**Inside `run_single_question()`** — this is the core:

```python
# 1. Call Claude API
response = client.messages.create(
    model="claude-haiku-4-5-20251001",
    temperature=0,              # deterministic for reproducibility
    system=EVAL_SYSTEM_PROMPT,  # "be concise, answer only"
    messages=[{"role": "user", "content": question.question}],
)

# 2. Grade the response
grade_result = grade(model_response, expected_answer, strategy)

# 3. Return structured result (with latency)
return EvalResult(question, model_response, grade_result, latency)
```

Two design decisions that matter here:
- **`temperature=0`**: Makes output reproducible. If you set it to 1, your eval scores will fluctuate across runs, and you can't tell if a score change is real or just randomness.
- **System prompt says "be concise"**: This directly affects grading. A verbose response like `"The capital of France is Paris, which is also known as the City of Light"` will fail `exact_match` but pass `contains`. The system prompt and grading strategy are coupled — change one, you must think about the other.

### Step 3: `grader.py` — Was the answer correct?

The `grade()` function dispatches to one of 3 strategies:

```
                     "Paris"  vs  "Paris"
                 ┌─  exact_match  ───────────→  1.0
                 │
grade() ─────────┤   "The capital is Paris"  vs  "Paris"
                 ├─  contains  ──────────────→  1.0  (Paris is in response)
                 │
                 │   "Roosters can't lay eggs"  vs  "Roosters don't lay eggs"
                 └─  llm_as_judge  ──────────→  0.9  (Claude judges it correct)
```

**Why 3 strategies?** They form a spectrum:

| | exact_match | contains | llm_as_judge |
|---|---|---|---|
| **Strictness** | Highest | Medium | Lowest |
| **Cost** | Free | Free | 1 API call per question |
| **Deterministic?** | Yes | Yes | No |
| **False positives** | None | Some ("Paris is NOT...") | Rare |
| **False negatives** | Many ("The answer is Paris") | Few | Very rare |

The key insight: **the same model gets different scores depending on the grader**. There's no "true" accuracy — only accuracy relative to a grading methodology.

### Step 4: `report.py` — Make the numbers meaningful

`generate_report()` takes the `EvalRun` (bag of results) and computes:

```
Overall metrics:
  ├── Accuracy: % of questions with score >= 0.5
  ├── Mean score: average of all scores (captures partial credit)
  └── Latency: avg/min/max response time

Breakdown by category (sorted worst-first):
  ├── trick:      ##........  33.3%    ← model struggles here
  ├── reasoning:  ######....  50.0%
  ├── geography:  #################### 100.0%
  └── ...

Breakdown by difficulty:
  ├── easy:   100%
  ├── medium:  80%
  └── hard:    33%   ← expected: harder = worse

Failures (every wrong answer):
  [trick_1] "How many times can you subtract 5 from 25?"
    Expected: once
    Got:      5
    Reason:   Response does not contain 'once'
```

The category and difficulty breakdowns are the most valuable part. An overall 87% accuracy hides the fact that the model might be 100% on easy geography but 0% on trick questions. **Slicing by dimensions reveals where the model actually fails.**

## Data Flow Summary

```
JSON file
  → list[EvalQuestion]                         # load_dataset()
    → for each: Claude API call → str           # run_single_question()
      → (str, expected) → GradeResult           # grade()
    → list[EvalResult]
  → EvalRun
    → formatted report string                   # generate_report()
```

Every piece of data flows forward through the pipeline. Nothing is mutated. Each step takes structured input and produces structured output. This makes it easy to swap any component — different dataset, different model, different grader, different report format — without touching the rest.
