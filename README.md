# evals

A hands-on project for learning how AI model evaluations work — by actually building and running them.

No frameworks, no magic. Just Python, the Claude API (via AWS Bedrock), and clear code that teaches you every concept along the way.

## What's this about?

Evals are tests for AI models. You ask the model questions, check if the answers are right, and generate a report. Simple idea, but the details are where it gets interesting:

- The **same model** gets different scores depending on how you grade it
- The **same questions** produce different results depending on your system prompt
- The **expensive model** isn't always better than the cheap one

This project lets you see all of that firsthand.

## What can you do?

### 1. Single model eval
Test one model, get a report with accuracy, category breakdown, and failure analysis.

```bash
python3 -m evals.main run
python3 -m evals.main run --model sonnet --strategy llm_as_judge
python3 -m evals.main run --strategy exact_match
```

### 2. Compare models side-by-side
Run the same questions against multiple models. See where the cheap model matches the expensive one (use the cheap one there) and where it doesn't (that's the cost of downgrading).

```bash
python3 -m evals.main compare
python3 -m evals.main compare --models haiku,sonnet,opus
python3 -m evals.main compare --strategy llm_as_judge
```

### 3. Prompt engineering eval
Same model, same questions, different system prompts. Scientifically test which prompt produces the best results instead of guessing.

```bash
python3 -m evals.main prompt-eval
python3 -m evals.main prompt-eval --model sonnet
python3 -m evals.main prompt-eval --prompts concise,chain_of_thought
```

## Setup

```bash
# Install the anthropic SDK with Bedrock support
python3 -m pip install anthropic[bedrock]

# You need a Bedrock API key CSV file (ABSK format)
# The default path is ~/Downloads/bedrock-long-term-api-key.csv
# Override it with --key-csv /path/to/your/key.csv
```

## Available models

| Shortcut | Model | What it's good for |
|----------|-------|-------------------|
| `haiku` | Claude Haiku 4.5 | Cheap & fast. Default for high-volume. |
| `sonnet` | Claude Sonnet 3.7 | Smarter. Good balance of cost and quality. |
| `opus` | Claude Opus 4.6 | Most capable. Expensive. For the hard stuff. |

## Grading strategies

| Strategy | How it works | Best for |
|----------|-------------|----------|
| `exact_match` | Lowercase string comparison | Short factual answers ("Paris", "42") |
| `contains` | Checks if expected answer is in the response | When models give verbose answers |
| `llm_as_judge` | Asks another LLM "was this correct?" | Open-ended or tricky questions |

## Project structure

```
evals/
├── evals/
│   ├── main.py          # CLI entry point
│   ├── runner.py         # Sends questions to the model
│   ├── grader.py         # Scores responses (3 strategies)
│   ├── report.py         # Generates analysis reports
│   ├── compare.py        # Side-by-side model comparison
│   ├── prompt_eval.py    # Prompt engineering eval
│   └── client.py         # Bedrock API client + cost calculation
├── datasets/
│   └── factual_qa.json   # 30 questions across 9 categories
└── .notes/               # Results and learnings
```

## Experiments to try

These are listed in order of "aha moment" potential:

1. **Run the same model with all 3 grading strategies.** Watch the accuracy change dramatically — same model, same answers, different scores. This teaches you that eval scores are only meaningful relative to their grading methodology.

2. **Compare haiku vs sonnet vs opus.** You'll find that the 15.8x more expensive model only beats the cheap one on a handful of questions. Most of the time, Haiku is good enough.

3. **Run the prompt engineering eval.** See how "think step by step" helps on trick questions but might hurt on simple ones. This is how you scientifically improve your prompts.

4. **Add your own questions.** Edit `datasets/factual_qa.json`. Try questions from your actual domain. The dataset is just a JSON array — add objects with `id`, `category`, `question`, `expected_answer`, and `difficulty`.

5. **Inspect the failures.** Every report lists which questions the model got wrong. Ask yourself: "Was the model wrong, or was the grader wrong?" You'll be surprised how often it's the grader.

## Key insights you'll discover

- **There's no single "accuracy" for a model.** It depends on what you ask, how you grade, and how you prompt.
- **Cheaper models are often good enough.** Haiku matches Sonnet/Opus on 85%+ of questions. The expensive model only matters at the margins.
- **Grading is harder than it looks.** "Ancient Egypt" vs "Ancient Egyptians" — both correct, but `contains` grading fails on it. This is why `llm_as_judge` exists.
- **Prompts matter more than you think.** The right system prompt can close the gap between a cheap model and an expensive one.
- **Eval failures are diagnostic gold.** They tell you exactly what to fix — whether that's your model, your prompt, or your grader.

## What's next

Ideas for extending this project:

- **Safety eval** — test what the model refuses to answer
- **Task-specific eval** — code generation, summarization, data extraction
- **Regression testing** — run evals in CI to catch prompt/model regressions
- **Async runner** — parallel API calls for faster eval runs
