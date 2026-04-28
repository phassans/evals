"""
Report Generator — turns raw eval results into actionable insights.

=== Why Reporting Matters ===

Raw eval results (a list of scores) are hard to interpret. Good reporting answers:
  1. "How good is this model overall?"        → Overall accuracy
  2. "Where does it struggle?"                → Breakdown by category/difficulty
  3. "Is it getting worse?"                   → Comparison across runs (not covered here)
  4. "Which specific questions did it fail?"  → Failure analysis

=== Key Metrics in Eval Reporting ===

ACCURACY: The percentage of questions scored >= threshold (usually 0.5).
  - This is the headline number: "Claude Haiku scores 87% on our factual QA eval."
  - But it can hide problems — 87% overall might mean 100% on easy + 50% on hard.

MEAN SCORE: The average score across all questions.
  - More nuanced than accuracy when using partial credit (LLM-as-judge).
  - Accuracy with threshold 0.5: scores of [1.0, 0.0, 0.7] → 66% accuracy
  - Mean score:                   scores of [1.0, 0.0, 0.7] → 0.57 average
  - Both are useful; report both.

CATEGORY BREAKDOWN: Scores sliced by category.
  - This is where the real insights are. A model might be great at geography
    but terrible at trick questions. You can't see this from the overall number.

LATENCY: How long the model takes to respond.
  - Critical for production systems. A model that's 95% accurate but takes 30s
    per question might be worse than one that's 90% accurate in 2s.
"""

from collections import defaultdict

from evals.client import calculate_cost
from evals.runner import EvalRun


def generate_report(eval_run: EvalRun) -> str:
    """
    Generate a human-readable report from an eval run.

    The report is structured in layers of increasing detail:
      1. Header: what was tested, when, how
      2. Overall metrics: the headline numbers
      3. Category breakdown: where the model shines and struggles
      4. Difficulty breakdown: does harder = worse?
      5. Failures: every question the model got wrong (for debugging)

    Returns a formatted string. In production, you'd also:
      - Save to a database for trend tracking
      - Generate charts (matplotlib/plotly)
      - Push to a dashboard (Braintrust, LangSmith, etc.)
      - Trigger alerts if accuracy drops below a threshold
    """
    results = eval_run.results
    if not results:
        return "No results to report."

    lines: list[str] = []

    # -----------------------------------------------------------------------
    # Section 1: Header
    # -----------------------------------------------------------------------
    lines.append("=" * 70)
    lines.append("  EVAL REPORT")
    lines.append("=" * 70)
    lines.append(f"  Model:            {eval_run.model}")
    lines.append(f"  Grading strategy: {eval_run.grading_strategy.value}")
    lines.append(f"  Timestamp:        {eval_run.run_timestamp}")
    lines.append(f"  Total questions:  {len(results)}")
    lines.append("")

    # -----------------------------------------------------------------------
    # Section 2: Overall Metrics
    # -----------------------------------------------------------------------
    scores = [r.grade_result.score for r in results]
    passing = [s for s in scores if s >= 0.5]
    latencies = [r.latency_seconds for r in results]

    accuracy = len(passing) / len(scores) * 100
    mean_score = sum(scores) / len(scores)
    avg_latency = sum(latencies) / len(latencies)

    lines.append("-" * 70)
    lines.append("  OVERALL METRICS")
    lines.append("-" * 70)
    lines.append(f"  Accuracy (≥0.5):    {accuracy:.1f}% ({len(passing)}/{len(scores)})")
    lines.append(f"  Mean score:         {mean_score:.3f}")
    lines.append(f"  Avg latency:        {avg_latency:.2f}s")
    lines.append(f"  Min/Max latency:    {min(latencies):.2f}s / {max(latencies):.2f}s")

    # Cost metrics
    total_input = sum(r.usage.input_tokens for r in results)
    total_output = sum(r.usage.output_tokens for r in results)
    total_cost = calculate_cost(eval_run.model, total_input, total_output)
    cost_per_q = total_cost / len(results) if results else 0

    lines.append(f"  Total tokens:       {total_input:,} in / {total_output:,} out")
    lines.append(f"  Total cost:         ${total_cost:.6f}")
    lines.append(f"  Cost per question:  ${cost_per_q:.6f}")
    lines.append("")

    # -----------------------------------------------------------------------
    # Section 3: Breakdown by Category
    # -----------------------------------------------------------------------
    # Group results by category and compute per-category stats.
    # This is the most useful part of the report — it tells you WHERE
    # the model is weak, not just that it's weak.
    lines.append("-" * 70)
    lines.append("  BREAKDOWN BY CATEGORY")
    lines.append("-" * 70)

    by_category: dict[str, list[float]] = defaultdict(list)
    for r in results:
        by_category[r.question.category].append(r.grade_result.score)

    # Sort categories by accuracy (worst first) — you want to see problems first
    sorted_cats = sorted(by_category.items(), key=lambda x: sum(x[1]) / len(x[1]))
    for cat, cat_scores in sorted_cats:
        cat_acc = sum(1 for s in cat_scores if s >= 0.5) / len(cat_scores) * 100
        cat_mean = sum(cat_scores) / len(cat_scores)
        bar = "█" * int(cat_acc / 5) + "░" * (20 - int(cat_acc / 5))
        lines.append(f"  {cat:<15} {bar} {cat_acc:5.1f}%  (mean: {cat_mean:.2f}, n={len(cat_scores)})")

    lines.append("")

    # -----------------------------------------------------------------------
    # Section 4: Breakdown by Difficulty
    # -----------------------------------------------------------------------
    lines.append("-" * 70)
    lines.append("  BREAKDOWN BY DIFFICULTY")
    lines.append("-" * 70)

    by_difficulty: dict[str, list[float]] = defaultdict(list)
    for r in results:
        by_difficulty[r.question.difficulty].append(r.grade_result.score)

    difficulty_order = {"easy": 0, "medium": 1, "hard": 2}
    sorted_diffs = sorted(
        by_difficulty.items(), key=lambda x: difficulty_order.get(x[0], 99)
    )
    for diff, diff_scores in sorted_diffs:
        diff_acc = sum(1 for s in diff_scores if s >= 0.5) / len(diff_scores) * 100
        diff_mean = sum(diff_scores) / len(diff_scores)
        bar = "█" * int(diff_acc / 5) + "░" * (20 - int(diff_acc / 5))
        lines.append(f"  {diff:<15} {bar} {diff_acc:5.1f}%  (mean: {diff_mean:.2f}, n={len(diff_scores)})")

    lines.append("")

    # -----------------------------------------------------------------------
    # Section 5: Failed Questions
    # -----------------------------------------------------------------------
    # Listing failures is critical. The overall accuracy tells you the model
    # has problems; the failure list tells you WHICH problems.
    failures = [r for r in results if r.grade_result.score < 0.5]

    lines.append("-" * 70)
    lines.append(f"  FAILURES ({len(failures)} questions)")
    lines.append("-" * 70)

    if not failures:
        lines.append("  No failures — perfect score!")
    else:
        for r in failures:
            lines.append(f"  [{r.question.id}] {r.question.question}")
            lines.append(f"    Expected:  {r.question.expected_answer}")
            lines.append(f"    Got:       {r.model_response[:100]}")
            lines.append(f"    Score:     {r.grade_result.score}")
            lines.append(f"    Reason:    {r.grade_result.reason}")
            lines.append("")

    lines.append("=" * 70)
    return "\n".join(lines)
