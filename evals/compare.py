"""
Model Comparison — run the same eval against multiple models and compare.

=== Why Compare Models? ===

The most common real-world eval question isn't "how good is this model?"
It's "WHICH model should I use?" And the answer is almost never simple:

  - Sonnet is smarter but costs ~15x more than Haiku and is slower
  - On easy questions, both get 100% — so Haiku is a better deal
  - On hard questions, Sonnet might pull ahead — worth the extra cost
  - On YOUR specific use case, the gap might be tiny or huge

A comparison eval quantifies this tradeoff so you can make data-driven
decisions instead of guessing.

=== The Smart Routing Insight ===

The real power of model comparison isn't just "pick one model." It's:

    "Route easy requests to the cheap model, hard ones to the expensive model."

If Haiku handles 80% of requests correctly and Sonnet handles 100%, you can:
  1. Try Haiku first (cheap)
  2. If Haiku's confidence is low, retry with Sonnet (expensive)
  3. Save ~60-70% on API costs vs always using Sonnet

This is called "model routing" or "cascading" and it's how most production
AI systems work. But you can only build it if you know WHERE each model fails —
which is exactly what this comparison tells you.

=== Reading the Comparison Report ===

The report shows a side-by-side table:

                          Haiku    Sonnet   Winner
  geography               100%     100%     TIE      ← use Haiku (cheaper)
  trick questions           50%     100%    Sonnet   ← route these to Sonnet
  overall                  86.7%   100%     Sonnet

  Questions where Haiku failed but Sonnet passed:     ← the "cost of downgrading"
  Questions where both failed:                         ← neither model handles these

The "Haiku failed, Sonnet passed" list is gold — it tells you exactly what you
lose by choosing the cheaper model, and whether those cases matter for your app.
"""

from collections import defaultdict

from evals.client import calculate_cost
from evals.grader import GradingStrategy
from evals.runner import EvalRun, run_eval


def run_comparison(
    client,
    models: list[str],
    model_labels: list[str],
    dataset_path: str,
    strategy: GradingStrategy,
) -> list[EvalRun]:
    """
    Run the same eval across multiple models.

    This is intentionally simple — just run_eval() in a loop. The comparison
    logic is all in the reporting, not in the running.

    We keep the same grading strategy across all models so the comparison is
    fair. Changing the grading strategy between models would be like giving
    one student a harder exam — the results wouldn't be comparable.

    Args:
        client: The Bedrock API client (shared across all runs)
        models: List of Bedrock model IDs to evaluate
        model_labels: Friendly names for the report (e.g., ["Haiku", "Sonnet"])
        dataset_path: Path to the dataset JSON file
        strategy: Grading strategy (same for all models)
    """
    runs = []
    for model, label in zip(models, model_labels):
        print(f"\n{'#'*60}")
        print(f"  MODEL: {label}")
        print(f"{'#'*60}")

        eval_run = run_eval(
            client=client,
            model=model,
            dataset_path=dataset_path,
            strategy=strategy,
        )
        runs.append(eval_run)

    return runs


def generate_comparison_report(
    runs: list[EvalRun],
    model_labels: list[str],
) -> str:
    """
    Generate a side-by-side comparison report.

    The report has four sections:
      1. Overall metrics — headline accuracy for each model
      2. Category breakdown — where each model shines/struggles
      3. Difficulty breakdown — how each model handles easy vs hard
      4. Disagreements — the most interesting part: where models differ

    The disagreements section is the most actionable. It answers:
      - "What do I lose by using the cheaper model?" (cheap failed, expensive passed)
      - "What can neither model handle?" (both failed — needs a different approach)
      - "Where am I overpaying?" (both passed — use the cheap one)
    """
    lines = []
    num_models = len(runs)

    # -----------------------------------------------------------------------
    # Section 1: Overall Metrics Side-by-Side
    # -----------------------------------------------------------------------
    lines.append("=" * 78)
    lines.append("  MODEL COMPARISON REPORT")
    lines.append("=" * 78)
    lines.append(f"  Grading strategy: {runs[0].grading_strategy.value}")
    lines.append(f"  Total questions:  {len(runs[0].results)}")
    lines.append("")

    # Build the header row
    header = f"  {'Metric':<25}"
    for label in model_labels:
        header += f"  {label:>12}"
    lines.append("-" * 78)
    lines.append(header)
    lines.append("-" * 78)

    # Accuracy row
    row = f"  {'Accuracy':<25}"
    accuracies = []
    for run in runs:
        scores = [r.grade_result.score for r in run.results]
        acc = sum(1 for s in scores if s >= 0.5) / len(scores) * 100
        accuracies.append(acc)
        row += f"  {acc:>11.1f}%"
    lines.append(row)

    # Mean score row
    row = f"  {'Mean score':<25}"
    for run in runs:
        scores = [r.grade_result.score for r in run.results]
        mean = sum(scores) / len(scores)
        row += f"  {mean:>12.3f}"
    lines.append(row)

    # Latency row
    row = f"  {'Avg latency':<25}"
    for run in runs:
        lats = [r.latency_seconds for r in run.results]
        avg = sum(lats) / len(lats)
        row += f"  {avg:>10.2f}s "
    lines.append(row)

    # Token usage rows
    row = f"  {'Total input tokens':<25}"
    for run in runs:
        total_in = sum(r.usage.input_tokens for r in run.results)
        row += f"  {total_in:>12,}"
    lines.append(row)

    row = f"  {'Total output tokens':<25}"
    for run in runs:
        total_out = sum(r.usage.output_tokens for r in run.results)
        row += f"  {total_out:>12,}"
    lines.append(row)

    # Cost rows
    row = f"  {'Total cost':<25}"
    total_costs = []
    for run in runs:
        total_in = sum(r.usage.input_tokens for r in run.results)
        total_out = sum(r.usage.output_tokens for r in run.results)
        cost = calculate_cost(run.model, total_in, total_out)
        total_costs.append(cost)
        row += f"  ${cost:>11.6f}"
    lines.append(row)

    row = f"  {'Cost per question':<25}"
    for i, run in enumerate(runs):
        cpq = total_costs[i] / len(run.results) if run.results else 0
        row += f"  ${cpq:>11.6f}"
    lines.append(row)

    # Cost multiplier (how much more expensive is each model vs the cheapest)
    if total_costs and min(total_costs) > 0:
        min_cost = min(total_costs)
        row = f"  {'Cost multiplier':<25}"
        for cost in total_costs:
            multiplier = cost / min_cost
            row += f"  {multiplier:>11.1f}x"
        lines.append(row)

    lines.append("")

    # -----------------------------------------------------------------------
    # Section 2: Category Breakdown
    # -----------------------------------------------------------------------
    lines.append("-" * 78)
    lines.append("  ACCURACY BY CATEGORY")

    header = f"  {'Category':<25}"
    for label in model_labels:
        header += f"  {label:>12}"
    header += f"  {'Winner':>10}"
    lines.append(header)
    lines.append("-" * 78)

    # Gather all categories from the first run
    categories = []
    seen = set()
    for r in runs[0].results:
        if r.question.category not in seen:
            categories.append(r.question.category)
            seen.add(r.question.category)

    for cat in categories:
        row = f"  {cat:<25}"
        cat_accs = []
        for run in runs:
            cat_results = [r for r in run.results if r.question.category == cat]
            cat_scores = [r.grade_result.score for r in cat_results]
            cat_acc = sum(1 for s in cat_scores if s >= 0.5) / len(cat_scores) * 100
            cat_accs.append(cat_acc)
            row += f"  {cat_acc:>11.1f}%"

        # Determine winner
        max_acc = max(cat_accs)
        min_acc = min(cat_accs)
        if max_acc == min_acc:
            row += f"  {'TIE':>10}"
        else:
            winner_idx = cat_accs.index(max_acc)
            row += f"  {model_labels[winner_idx]:>10}"

        lines.append(row)

    lines.append("")

    # -----------------------------------------------------------------------
    # Section 3: Difficulty Breakdown
    # -----------------------------------------------------------------------
    lines.append("-" * 78)
    lines.append("  ACCURACY BY DIFFICULTY")

    header = f"  {'Difficulty':<25}"
    for label in model_labels:
        header += f"  {label:>12}"
    header += f"  {'Winner':>10}"
    lines.append(header)
    lines.append("-" * 78)

    difficulty_order = {"easy": 0, "medium": 1, "hard": 2}
    difficulties = sorted(
        set(r.question.difficulty for r in runs[0].results),
        key=lambda d: difficulty_order.get(d, 99),
    )

    for diff in difficulties:
        row = f"  {diff:<25}"
        diff_accs = []
        for run in runs:
            diff_results = [r for r in run.results if r.question.difficulty == diff]
            diff_scores = [r.grade_result.score for r in diff_results]
            diff_acc = sum(1 for s in diff_scores if s >= 0.5) / len(diff_scores) * 100
            diff_accs.append(diff_acc)
            row += f"  {diff_acc:>11.1f}%"

        max_acc = max(diff_accs)
        min_acc = min(diff_accs)
        if max_acc == min_acc:
            row += f"  {'TIE':>10}"
        else:
            winner_idx = diff_accs.index(max_acc)
            row += f"  {model_labels[winner_idx]:>10}"

        lines.append(row)

    lines.append("")

    # -----------------------------------------------------------------------
    # Section 4: Disagreements (the most valuable part)
    # -----------------------------------------------------------------------
    # Compare the first two models (typically cheap vs expensive).
    # This section answers: "What do I lose by using the cheaper model?"
    if num_models >= 2:
        lines.append("-" * 78)
        lines.append(f"  HEAD-TO-HEAD: {model_labels[0]} vs {model_labels[1]}")
        lines.append("-" * 78)

        cheap_passed_expensive_failed = []  # Cheap model is surprisingly better
        cheap_failed_expensive_passed = []  # Cost of downgrading to cheap model
        both_failed = []                     # Neither model handles these
        both_passed = []                     # Use the cheap model here

        for r0, r1 in zip(runs[0].results, runs[1].results):
            p0 = r0.grade_result.score >= 0.5
            p1 = r1.grade_result.score >= 0.5

            if p0 and p1:
                both_passed.append((r0, r1))
            elif p0 and not p1:
                cheap_passed_expensive_failed.append((r0, r1))
            elif not p0 and p1:
                cheap_failed_expensive_passed.append((r0, r1))
            else:
                both_failed.append((r0, r1))

        total = len(runs[0].results)

        lines.append(f"  Both passed:              {len(both_passed):>3}/{total}  "
                      f"← use {model_labels[0]} here (cheaper, same result)")
        lines.append(f"  {model_labels[0]} failed, {model_labels[1]} passed:  "
                      f"{len(cheap_failed_expensive_passed):>3}/{total}  "
                      f"← cost of using {model_labels[0]}")
        lines.append(f"  {model_labels[0]} passed, {model_labels[1]} failed:  "
                      f"{len(cheap_passed_expensive_failed):>3}/{total}  "
                      f"← {model_labels[0]} surprisingly better")
        lines.append(f"  Both failed:              {len(both_failed):>3}/{total}  "
                      f"← neither model handles these")
        lines.append("")

        # Detail the disagreements — these are the most interesting cases
        if cheap_failed_expensive_passed:
            lines.append(f"  COST OF DOWNGRADING (what you lose with {model_labels[0]}):")
            lines.append("")
            for r0, r1 in cheap_failed_expensive_passed:
                lines.append(f"    [{r0.question.id}] {r0.question.question}")
                lines.append(f"      Expected:          {r0.question.expected_answer}")
                lines.append(f"      {model_labels[0]:<8} said:    {r0.model_response[:70]}")
                lines.append(f"      {model_labels[1]:<8} said:    {r1.model_response[:70]}")
                lines.append("")

        if both_failed:
            lines.append(f"  UNSOLVED (neither model got these right):")
            lines.append("")
            for r0, r1 in both_failed:
                lines.append(f"    [{r0.question.id}] {r0.question.question}")
                lines.append(f"      Expected:          {r0.question.expected_answer}")
                lines.append(f"      {model_labels[0]:<8} said:    {r0.model_response[:70]}")
                lines.append(f"      {model_labels[1]:<8} said:    {r1.model_response[:70]}")
                lines.append("")

        if cheap_passed_expensive_failed:
            lines.append(f"  SURPRISES ({model_labels[0]} beat {model_labels[1]} on these):")
            lines.append("")
            for r0, r1 in cheap_passed_expensive_failed:
                lines.append(f"    [{r0.question.id}] {r0.question.question}")
                lines.append(f"      Expected:          {r0.question.expected_answer}")
                lines.append(f"      {model_labels[0]:<8} said:    {r0.model_response[:70]}")
                lines.append(f"      {model_labels[1]:<8} said:    {r1.model_response[:70]}")
                lines.append("")

        # -----------------------------------------------------------------------
        # Section 5: Cost-Benefit Summary
        # -----------------------------------------------------------------------
        lines.append("-" * 78)
        lines.append("  COST-BENEFIT SUMMARY")
        lines.append("-" * 78)

        # Calculate cost comparison
        cost_0_in = sum(r.usage.input_tokens for r in runs[0].results)
        cost_0_out = sum(r.usage.output_tokens for r in runs[0].results)
        cost_1_in = sum(r.usage.input_tokens for r in runs[1].results)
        cost_1_out = sum(r.usage.output_tokens for r in runs[1].results)
        cost_cheap = calculate_cost(runs[0].model, cost_0_in, cost_0_out)
        cost_expensive = calculate_cost(runs[1].model, cost_1_in, cost_1_out)

        acc_cheap = accuracies[0]
        acc_expensive = accuracies[1]
        acc_gap = acc_expensive - acc_cheap

        if cost_cheap > 0:
            cost_ratio = cost_expensive / cost_cheap
        else:
            cost_ratio = float('inf')

        lines.append(f"  Accuracy gap:       {acc_gap:+.1f}% ({model_labels[1]} vs {model_labels[0]})")
        lines.append(f"  Cost ratio:         {model_labels[1]} is {cost_ratio:.1f}x more expensive")
        lines.append("")

        if len(cheap_failed_expensive_passed) == 0:
            lines.append(f"  VERDICT: {model_labels[0]} matches {model_labels[1]} on every question.")
            lines.append(f"  Use {model_labels[0]} — same quality, {cost_ratio:.1f}x cheaper.")
        elif acc_gap <= 5:
            pct = len(cheap_failed_expensive_passed) / total * 100
            lines.append(f"  VERDICT: {model_labels[1]} only beats {model_labels[0]} "
                          f"on {len(cheap_failed_expensive_passed)} questions ({pct:.0f}%).")
            lines.append(f"  The {acc_gap:.1f}% accuracy gain costs {cost_ratio:.1f}x more.")
            lines.append(f"  Consider: Use {model_labels[0]} as default, "
                          f"route hard cases to {model_labels[1]}.")
        else:
            pct = len(cheap_failed_expensive_passed) / total * 100
            lines.append(f"  VERDICT: {model_labels[1]} beats {model_labels[0]} "
                          f"on {len(cheap_failed_expensive_passed)} questions ({pct:.0f}%).")
            lines.append(f"  The {acc_gap:.1f}% accuracy gain costs {cost_ratio:.1f}x more.")
            lines.append(f"  For {total * 1000:,} questions/month:")
            lines.append(f"    {model_labels[0]:>8}: ${cost_cheap * 1000:.2f}/month")
            lines.append(f"    {model_labels[1]:>8}: ${cost_expensive * 1000:.2f}/month")
            lines.append(f"    Savings:  ${(cost_expensive - cost_cheap) * 1000:.2f}/month "
                          f"by using {model_labels[0]}")

        lines.append("")

    lines.append("=" * 78)
    return "\n".join(lines)
