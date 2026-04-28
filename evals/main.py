"""
Main entry point — ties the entire eval pipeline together.

=== How to Run ===

    # Single model eval (default: Haiku with "contains" grading)
    python3 -m evals.main
    python3 -m evals.main --model sonnet --strategy llm_as_judge
    python3 -m evals.main --strategy exact_match

    # Compare two models side-by-side (the money question)
    python3 -m evals.main compare
    python3 -m evals.main compare --strategy llm_as_judge

=== What to Learn From This ===

  EXPERIMENT 1: Compare grading strategies
    Run with --strategy exact_match, then --strategy contains, then --strategy llm_as_judge.
    The same model gets DIFFERENT scores depending on how you grade.

  EXPERIMENT 2: Compare models
    Run: python3 -m evals.main compare
    See exactly where Haiku fails and Sonnet succeeds.

  EXPERIMENT 3: Compare models with LLM-as-judge
    Run: python3 -m evals.main compare --strategy llm_as_judge
    The most flexible grading — see how scores change.

  EXPERIMENT 4: Add your own questions
    Add questions to datasets/factual_qa.json and re-run.
"""

import argparse
from pathlib import Path

from evals.client import BEDROCK_MODELS, create_client, resolve_model
from evals.compare import generate_comparison_report, run_comparison
from evals.grader import GradingStrategy
from evals.prompt_eval import (
    PROMPT_VARIANTS,
    generate_prompt_eval_report,
    run_prompt_eval,
)
from evals.report import generate_report
from evals.runner import run_eval

# Default path to the Bedrock API key CSV
DEFAULT_KEY_PATH = "/Users/pramod/Downloads/bedrock-long-term-api-key.csv"
DEFAULT_DATASET = str(Path(__file__).parent.parent / "datasets" / "factual_qa.json")


def add_common_args(parser):
    """Add arguments shared by both 'run' and 'compare' commands."""
    parser.add_argument(
        "--dataset",
        default=DEFAULT_DATASET,
        help="Path to the dataset JSON file.",
    )
    parser.add_argument(
        "--strategy",
        default="contains",
        choices=["exact_match", "contains", "llm_as_judge"],
        help="Grading strategy (default: contains).",
    )
    parser.add_argument(
        "--key-csv",
        default=DEFAULT_KEY_PATH,
        help="Path to the Bedrock long-term API key CSV file.",
    )
    parser.add_argument(
        "--region",
        default="us-east-1",
        help="AWS region for Bedrock (default: us-east-1).",
    )


def cmd_run(args):
    """Run a single-model eval."""
    model = resolve_model(args.model)
    strategy = GradingStrategy(args.strategy)
    client = create_client(csv_path=args.key_csv, region=args.region)

    eval_run = run_eval(
        client=client,
        model=model,
        dataset_path=args.dataset,
        strategy=strategy,
    )

    report = generate_report(eval_run)
    print("\n")
    print(report)


def cmd_prompt_eval(args):
    """Run a prompt engineering eval — same model, different system prompts."""
    model = resolve_model(args.model)
    strategy = GradingStrategy(args.strategy)
    client = create_client(csv_path=args.key_csv, region=args.region)

    prompt_names = [p.strip() for p in args.prompts.split(",")]

    results = run_prompt_eval(
        client=client,
        model=model,
        dataset_path=args.dataset,
        strategy=strategy,
        prompt_names=prompt_names,
    )

    report = generate_prompt_eval_report(results)
    print("\n")
    print(report)


def cmd_compare(args):
    """Run a side-by-side model comparison."""
    strategy = GradingStrategy(args.strategy)
    client = create_client(csv_path=args.key_csv, region=args.region)

    # Resolve model names → Bedrock IDs
    model_names = args.models.split(",")
    model_ids = [resolve_model(m.strip()) for m in model_names]

    # Use the short names as labels if they're shortcuts, otherwise abbreviate
    labels = []
    for name in model_names:
        name = name.strip()
        if name in BEDROCK_MODELS:
            labels.append(name.capitalize())
        else:
            # Use last meaningful part of the model ID
            labels.append(name.split(".")[-1][:20])

    runs = run_comparison(
        client=client,
        models=model_ids,
        model_labels=labels,
        dataset_path=args.dataset,
        strategy=strategy,
    )

    report = generate_comparison_report(runs, labels)
    print("\n")
    print(report)


def main():
    parser = argparse.ArgumentParser(
        description="AI model evaluation toolkit",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    subparsers = parser.add_subparsers(dest="command")

    # --- "run" subcommand (also the default) ---
    run_parser = subparsers.add_parser(
        "run",
        help="Evaluate a single model",
        epilog=f"Available model shortcuts: {', '.join(BEDROCK_MODELS.keys())}",
    )
    run_parser.add_argument(
        "--model",
        default="haiku",
        help="Model to evaluate: 'haiku', 'sonnet', or full Bedrock ID. (default: haiku)",
    )
    add_common_args(run_parser)

    # --- "compare" subcommand ---
    compare_parser = subparsers.add_parser(
        "compare",
        help="Compare multiple models side-by-side",
        epilog=f"Available model shortcuts: {', '.join(BEDROCK_MODELS.keys())}",
    )
    compare_parser.add_argument(
        "--models",
        default="haiku,sonnet",
        help="Comma-separated model names to compare. (default: haiku,sonnet)",
    )
    add_common_args(compare_parser)

    # --- "prompt-eval" subcommand ---
    prompt_parser = subparsers.add_parser(
        "prompt-eval",
        help="Compare different system prompts on the same model",
        epilog=f"Available prompts: {', '.join(PROMPT_VARIANTS.keys())}",
    )
    prompt_parser.add_argument(
        "--model",
        default="haiku",
        help="Model to test prompts on. (default: haiku)",
    )
    prompt_parser.add_argument(
        "--prompts",
        default=",".join(PROMPT_VARIANTS.keys()),
        help="Comma-separated prompt names to test. "
        f"Available: {', '.join(PROMPT_VARIANTS.keys())}",
    )
    add_common_args(prompt_parser)

    args = parser.parse_args()

    # Default to "run" if no subcommand given (backwards compatible)
    if args.command is None:
        # Re-parse with "run" as default
        args = parser.parse_args(["run"] + __import__("sys").argv[1:])

    if args.command == "run":
        cmd_run(args)
    elif args.command == "compare":
        cmd_compare(args)
    elif args.command == "prompt-eval":
        cmd_prompt_eval(args)


if __name__ == "__main__":
    main()
