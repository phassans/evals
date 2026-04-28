# What are Evals?

**Evals are tests for AI models.** That's it.

Just like you write unit tests to check if your code works correctly, evals check if an AI model gives correct answers. The difference is that AI outputs are fuzzy — there's no simple `assert output == expected` because the model might say "Paris", "It's Paris", or "The capital is Paris, a city in France". All correct, all different strings.

## What are we trying to do?

We're answering one question: **"How good is this model?"**

More specifically:
- How often does it get the right answer? (accuracy)
- What topics is it good/bad at? (category breakdown)
- Does it struggle with harder questions? (difficulty breakdown)
- When it fails, *how* does it fail? (failure analysis)

## The real-world analogy

Think of it like grading a student's exam:

```
1. You write the exam        →  we wrote datasets/factual_qa.json
                                 (15 questions with answer keys)

2. Student takes the exam    →  we send each question to Claude
                                 and record what it says

3. Teacher grades the exam   →  our grader.py compares the model's
                                 answers against the answer key

4. Report card               →  report.py summarizes: "87% overall,
                                 strong in geography, weak on trick questions"
```

## Why do people build evals?

Three practical reasons:

**1. Pick the right model.** You're choosing between Haiku (cheap/fast) and Sonnet (smart/expensive). Run the same eval on both — if Haiku scores 95% on your use case, why pay for Sonnet?

**2. Catch regressions.** You update your system prompt. Did it make things better or worse? Run the eval before and after — the numbers tell you.

**3. Find blind spots.** Overall accuracy looks great at 90%. But the breakdown reveals: 100% on easy questions, 40% on trick questions. Now you know where to focus — maybe you need better prompting for edge cases, or a more capable model, or to add examples to the prompt.

## The one key insight

**There is no single "score" for a model.** The score depends on:
- **What you ask** (easy facts vs tricky reasoning)
- **How you grade** (exact match says 60%, llm-as-judge says 85% — same model, same questions)
- **How you prompt** (telling the model "be concise" vs "explain your reasoning" changes everything)

That's why evals are a practice, not a one-time measurement. Our project lets you play with all three knobs and see how the results change.
