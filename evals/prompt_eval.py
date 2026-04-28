"""
Prompt Engineering Eval — test different system prompts on the same model.

=== Why Evaluate Prompts? ===

Prompt engineering is the most common way to improve AI output quality.
But most teams do it by vibes: "I think this prompt is better." That's
like shipping code without tests.

A prompt eval makes it scientific:
  1. Define 2-3 candidate prompts
  2. Run the same questions against each
  3. Measure which prompt produces more correct answers
  4. Ship the winner

=== What You'll Learn ===

Different prompts have different strengths:

  "Answer concisely"
    → Great for factual questions (short answers match the grader)
    → Bad for reasoning (skips the thinking, jumps to wrong answer)

  "Think step by step, then give your final answer"
    → Great for reasoning and trick questions (catches traps)
    → Might hurt on simple facts (overthinks, gives verbose answers)

  "Answer with exactly one word or number"
    → Perfect for grading (exact match works great)
    → Terrible for trick questions (can't explain why the question is flawed)

This is the core tradeoff in prompt engineering:
  CONCISENESS helps grading but hurts reasoning.
  VERBOSITY helps reasoning but hurts grading.

There's no universal best prompt — it depends on your use case.
That's why you eval.

=== Reading the Report ===

The report shows each prompt's accuracy side-by-side, broken down by
category and difficulty. Look for:

  - Which prompt wins OVERALL? (the headline number)
  - Which prompt wins on HARD questions? (where it matters most)
  - Which prompt wins on TRICK questions? (reasoning vs rote recall)
  - Are there prompts that HURT performance? (compared to a simple baseline)
"""

import time
from dataclasses import dataclass, field
from collections import defaultdict

from evals.client import calculate_cost
from evals.grader import GradingStrategy, grade
from evals.runner import EvalQuestion, EvalResult, EvalRun, TokenUsage, load_dataset


# ---------------------------------------------------------------------------
# Prompt definitions
# ---------------------------------------------------------------------------
# Each prompt is a (name, system_prompt) pair. The name is used in the report.
#
# These are real prompt engineering patterns used in production:

PROMPT_VARIANTS = {
    "concise": (
        "You are being evaluated on your knowledge and reasoning. "
        "Answer each question as concisely as possible. "
        "Give ONLY the answer — no explanations, no preamble, no caveats. "
        "If the question contains a trick or false premise, point that out briefly."
    ),

    "chain_of_thought": (
        "You are being evaluated on your knowledge and reasoning. "
        "For each question, think through it step by step in your head, "
        "then give ONLY your final answer on the last line. "
        "If the question contains a trick or false premise, point that out. "
        "Format: just the answer, nothing else."
    ),

    "one_word": (
        "You are being evaluated. Answer each question with exactly one word "
        "or one number. Nothing else. No punctuation. No explanation."
    ),

    "expert": (
        "You are a world-class expert being tested. "
        "Read each question carefully — many contain tricks, wordplay, or "
        "logical traps designed to fool you. Think critically before answering. "
        "Give ONLY the answer, no explanation."
    ),
}


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------

def run_prompt_eval(
    client,
    model: str,
    dataset_path: str,
    strategy: GradingStrategy,
    prompt_names: list[str] = None,
) -> list[tuple[str, EvalRun]]:
    """
    Run the same dataset with different system prompts on the same model.

    This is the prompt engineering eval loop:
      for each prompt:
          for each question:
              send (prompt + question) → model → grade response

    We fix the model and grading strategy so the ONLY variable is the prompt.
    This is controlled experimentation — change one thing at a time.

    Returns a list of (prompt_name, EvalRun) tuples.
    """
    if prompt_names is None:
        prompt_names = list(PROMPT_VARIANTS.keys())

    questions = load_dataset(dataset_path)
    results = []

    for prompt_name in prompt_names:
        system_prompt = PROMPT_VARIANTS[prompt_name]

        print(f"\n{'#'*60}")
        print(f"  PROMPT: {prompt_name}")
        print(f"  \"{system_prompt[:70]}...\"")
        print(f"{'#'*60}")

        eval_run = EvalRun(model=model, grading_strategy=strategy)

        for i, question in enumerate(questions, 1):
            print(f"  [{i}/{len(questions)}] {question.id}: {question.question[:50]}...")

            start_time = time.time()

            response = client.messages.create(
                model=model,
                max_tokens=200,
                temperature=0,
                system=system_prompt,
                messages=[{"role": "user", "content": question.question}],
            )

            model_response = response.content[0].text.strip()
            latency = time.time() - start_time

            usage = TokenUsage(
                input_tokens=response.usage.input_tokens,
                output_tokens=response.usage.output_tokens,
            )

            grade_result = grade(
                model_response=model_response,
                expected_answer=question.expected_answer,
                strategy=strategy,
                original_question=question.question,
                client=client,
            )

            result = EvalResult(
                question=question,
                model_response=model_response,
                grade_result=grade_result,
                latency_seconds=round(latency, 2),
                usage=usage,
            )
            eval_run.results.append(result)

            icon = "✓" if result.grade_result.score >= 0.5 else "✗"
            print(f"           {icon} Score: {result.grade_result.score} "
                  f"({result.latency_seconds}s)")
            print(f"             Model said: {result.model_response[:80]}")
            print()

        results.append((prompt_name, eval_run))

    return results


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

def generate_prompt_eval_report(
    results: list[tuple[str, EvalRun]],
) -> str:
    """
    Generate a comparison report across prompt variants.

    Structure:
      1. Overall accuracy per prompt
      2. Category breakdown — which prompt wins where
      3. Difficulty breakdown — does chain-of-thought help on hard questions?
      4. Interesting disagreements — questions where prompts gave different results
    """
    lines = []
    prompt_names = [name for name, _ in results]
    runs = [run for _, run in results]
    model = runs[0].model

    lines.append("=" * 78)
    lines.append("  PROMPT ENGINEERING EVAL REPORT")
    lines.append("=" * 78)
    lines.append(f"  Model:    {model}")
    lines.append(f"  Grading:  {runs[0].grading_strategy.value}")
    lines.append(f"  Questions: {len(runs[0].results)}")
    lines.append(f"  Prompts tested: {len(prompt_names)}")
    lines.append("")

    # Show each prompt (abbreviated)
    for name in prompt_names:
        prompt_text = PROMPT_VARIANTS[name][:60]
        lines.append(f"    {name:<20} \"{prompt_text}...\"")
    lines.append("")

    # -----------------------------------------------------------------------
    # Section 1: Overall metrics
    # -----------------------------------------------------------------------
    header = f"  {'Metric':<25}"
    for name in prompt_names:
        header += f"  {name:>14}"
    lines.append("-" * 78)
    lines.append(header)
    lines.append("-" * 78)

    # Accuracy
    row = f"  {'Accuracy':<25}"
    accuracies = []
    for _, run in results:
        scores = [r.grade_result.score for r in run.results]
        acc = sum(1 for s in scores if s >= 0.5) / len(scores) * 100
        accuracies.append(acc)
        row += f"  {acc:>13.1f}%"
    lines.append(row)

    # Mark the winner
    best_acc = max(accuracies)
    best_idx = accuracies.index(best_acc)

    # Latency
    row = f"  {'Avg latency':<25}"
    for _, run in results:
        lats = [r.latency_seconds for r in run.results]
        avg = sum(lats) / len(lats)
        row += f"  {avg:>12.2f}s "
    lines.append(row)

    # Cost
    row = f"  {'Total cost':<25}"
    for _, run in results:
        total_in = sum(r.usage.input_tokens for r in run.results)
        total_out = sum(r.usage.output_tokens for r in run.results)
        cost = calculate_cost(run.model, total_in, total_out)
        row += f"  ${cost:>13.6f}"
    lines.append(row)

    # Output tokens (shows verbosity)
    row = f"  {'Avg output tokens':<25}"
    for _, run in results:
        avg_out = sum(r.usage.output_tokens for r in run.results) / len(run.results)
        row += f"  {avg_out:>14.1f}"
    lines.append(row)

    lines.append("")
    lines.append(f"  >>> BEST OVERALL: {prompt_names[best_idx]} ({best_acc:.1f}%)")
    lines.append("")

    # -----------------------------------------------------------------------
    # Section 2: Category breakdown
    # -----------------------------------------------------------------------
    lines.append("-" * 78)
    lines.append("  ACCURACY BY CATEGORY")
    header = f"  {'Category':<20}"
    for name in prompt_names:
        header += f"  {name:>14}"
    header += f"  {'Best':>10}"
    lines.append(header)
    lines.append("-" * 78)

    categories = []
    seen = set()
    for r in runs[0].results:
        if r.question.category not in seen:
            categories.append(r.question.category)
            seen.add(r.question.category)

    for cat in categories:
        row = f"  {cat:<20}"
        cat_accs = []
        for _, run in results:
            cat_results = [r for r in run.results if r.question.category == cat]
            cat_scores = [r.grade_result.score for r in cat_results]
            cat_acc = sum(1 for s in cat_scores if s >= 0.5) / len(cat_scores) * 100
            cat_accs.append(cat_acc)
            row += f"  {cat_acc:>13.1f}%"

        max_acc = max(cat_accs)
        min_acc = min(cat_accs)
        if max_acc == min_acc:
            row += f"  {'TIE':>10}"
        else:
            winner_idx = cat_accs.index(max_acc)
            row += f"  {prompt_names[winner_idx]:>10}"

        lines.append(row)

    lines.append("")

    # -----------------------------------------------------------------------
    # Section 3: Difficulty breakdown
    # -----------------------------------------------------------------------
    lines.append("-" * 78)
    lines.append("  ACCURACY BY DIFFICULTY")
    header = f"  {'Difficulty':<20}"
    for name in prompt_names:
        header += f"  {name:>14}"
    header += f"  {'Best':>10}"
    lines.append(header)
    lines.append("-" * 78)

    difficulty_order = {"easy": 0, "medium": 1, "hard": 2}
    difficulties = sorted(
        set(r.question.difficulty for r in runs[0].results),
        key=lambda d: difficulty_order.get(d, 99),
    )

    for diff in difficulties:
        row = f"  {diff:<20}"
        diff_accs = []
        for _, run in results:
            diff_results = [r for r in run.results if r.question.difficulty == diff]
            diff_scores = [r.grade_result.score for r in diff_results]
            diff_acc = sum(1 for s in diff_scores if s >= 0.5) / len(diff_scores) * 100
            diff_accs.append(diff_acc)
            row += f"  {diff_acc:>13.1f}%"

        max_acc = max(diff_accs)
        min_acc = min(diff_accs)
        if max_acc == min_acc:
            row += f"  {'TIE':>10}"
        else:
            winner_idx = diff_accs.index(max_acc)
            row += f"  {prompt_names[winner_idx]:>10}"

        lines.append(row)

    lines.append("")

    # -----------------------------------------------------------------------
    # Section 4: Interesting disagreements
    # -----------------------------------------------------------------------
    lines.append("-" * 78)
    lines.append("  INTERESTING CASES (where prompts disagree)")
    lines.append("-" * 78)

    # Find questions where at least one prompt passed and one failed
    disagreements = []
    for q_idx in range(len(runs[0].results)):
        scores = [run.results[q_idx].grade_result.score for _, run in results]
        passed = [s >= 0.5 for s in scores]
        if any(passed) and not all(passed):
            disagreements.append(q_idx)

    if not disagreements:
        lines.append("  All prompts agree on every question.")
    else:
        lines.append(f"  {len(disagreements)} questions where prompts gave different results:")
        lines.append("")

        for q_idx in disagreements:
            q = runs[0].results[q_idx].question
            lines.append(f"  [{q.id}] {q.question}")
            lines.append(f"    Expected: {q.expected_answer}")
            for name, run in results:
                r = run.results[q_idx]
                icon = "✓" if r.grade_result.score >= 0.5 else "✗"
                lines.append(f"    {icon} {name:<20} → {r.model_response[:60]}")
            lines.append("")

    # -----------------------------------------------------------------------
    # Section 5: Recommendation
    # -----------------------------------------------------------------------
    lines.append("-" * 78)
    lines.append("  RECOMMENDATION")
    lines.append("-" * 78)

    # Find best prompt for hard questions specifically
    hard_accs = []
    for _, run in results:
        hard_results = [r for r in run.results if r.question.difficulty == "hard"]
        if hard_results:
            hard_scores = [r.grade_result.score for r in hard_results]
            hard_acc = sum(1 for s in hard_scores if s >= 0.5) / len(hard_scores) * 100
        else:
            hard_acc = 0
        hard_accs.append(hard_acc)

    best_overall_idx = accuracies.index(max(accuracies))
    best_hard_idx = hard_accs.index(max(hard_accs))

    if best_overall_idx == best_hard_idx:
        lines.append(f"  Best prompt overall AND on hard questions: {prompt_names[best_overall_idx]}")
        lines.append(f"    Overall: {accuracies[best_overall_idx]:.1f}%  |  Hard: {hard_accs[best_hard_idx]:.1f}%")
    else:
        lines.append(f"  Best overall:       {prompt_names[best_overall_idx]} ({accuracies[best_overall_idx]:.1f}%)")
        lines.append(f"  Best on hard:       {prompt_names[best_hard_idx]} ({hard_accs[best_hard_idx]:.1f}%)")
        lines.append("")
        lines.append(f"  Trade-off: '{prompt_names[best_hard_idx]}' is better on hard questions")
        lines.append(f"  but '{prompt_names[best_overall_idx]}' wins overall.")
        lines.append(f"  Choose based on whether your use case is more about")
        lines.append(f"  easy/factual questions or hard/reasoning questions.")

    lines.append("")
    lines.append("=" * 78)
    return "\n".join(lines)
