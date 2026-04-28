"""
Eval Runner — orchestrates sending prompts to the model and collecting results.

=== The Eval Pipeline ===

Every eval system follows the same basic pipeline:

    Dataset  →  Runner  →  Grader  →  Report
    (inputs)    (LLM calls) (scoring)  (analysis)

This module is the RUNNER step. Its responsibilities:
  1. Load the dataset (questions + expected answers)
  2. Build a prompt for each question
  3. Send each prompt to the model under test
  4. Collect the raw responses
  5. Pass each (response, expected_answer) pair to the grader
  6. Return structured results for reporting

=== Key Design Decisions ===

SYSTEM PROMPT: We use a system prompt that asks the model to be concise. This is
critical for evals — if the model writes a 500-word essay for each question, grading
becomes much harder. In production evals, the system prompt is often the thing being
evaluated (e.g., "does this system prompt make the model more accurate?").

TEMPERATURE: We set temperature=0 for reproducibility. Higher temperatures mean
more random outputs, which means your eval scores will fluctuate between runs.
For benchmarking, you want deterministic results. (Temperature=0 isn't truly
deterministic with all providers, but it's the closest you can get.)

SEQUENTIAL vs PARALLEL: This runner sends requests one at a time (sequentially).
Production eval systems use async/parallel requests for speed. We keep it sequential
here for simplicity and to stay within rate limits.
"""

import json
import time
from dataclasses import dataclass, field
from pathlib import Path

from evals.grader import GradeResult, GradingStrategy, grade


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass
class EvalQuestion:
    """
    A single question in an eval dataset.

    This is the fundamental unit of an eval. Each question has:
      - id: Unique identifier for tracking (e.g., "geo_1")
      - category: Grouping for analysis (e.g., "geography", "math")
      - question: The actual prompt sent to the model
      - expected_answer: What we consider the correct answer
      - difficulty: For slicing results (e.g., "is the model worse on hard questions?")
    """

    id: str
    category: str
    question: str
    expected_answer: str
    difficulty: str = "medium"


@dataclass
class TokenUsage:
    """
    Token counts from a single API call.

    Tokens are the billing unit for LLMs. Every API call consumes:
      - input_tokens: How many tokens were in your prompt (question + system prompt)
      - output_tokens: How many tokens the model generated in its response

    Why track this?
      - Cost: You're billed per token. Input and output have different prices.
      - Budget: "This eval run cost $0.42" lets you plan larger eval runs.
      - Efficiency: A model that uses 50 output tokens vs 10 for the same answer
        is wasting money. The system prompt "be concise" directly reduces this.
    """

    input_tokens: int = 0
    output_tokens: int = 0


@dataclass
class EvalResult:
    """
    The result of evaluating a single question.

    Captures everything you need to analyze the eval:
      - The original question (for context)
      - What the model actually said
      - The grade it received
      - How long it took (latency matters for production systems)
      - Token usage (for cost calculation)
    """

    question: EvalQuestion
    model_response: str
    grade_result: GradeResult
    latency_seconds: float
    usage: TokenUsage = field(default_factory=TokenUsage)


@dataclass
class EvalRun:
    """
    A complete eval run — all results from one evaluation session.

    This is the top-level object returned by the runner. It contains:
      - Which model was tested
      - Which grading strategy was used
      - All individual results
      - When the eval was run

    Think of this like a test suite result: it groups individual test results
    together with metadata about how the tests were run.
    """

    model: str
    grading_strategy: GradingStrategy
    results: list[EvalResult] = field(default_factory=list)
    run_timestamp: str = field(default_factory=lambda: time.strftime("%Y-%m-%d %H:%M:%S"))


# ---------------------------------------------------------------------------
# Dataset loading
# ---------------------------------------------------------------------------

def load_dataset(path: str) -> list[EvalQuestion]:
    """
    Load eval questions from a JSON file.

    In production eval systems, datasets come from many sources:
      - JSON/JSONL files (like we use here — simplest)
      - Databases (for large datasets)
      - HuggingFace datasets (standard in ML research)
      - Spreadsheets (common for human-curated evals)

    The format doesn't matter much — what matters is that each entry has
    a question and an expected answer.
    """
    raw = json.loads(Path(path).read_text())
    return [
        EvalQuestion(
            id=item["id"],
            category=item["category"],
            question=item["question"],
            expected_answer=item["expected_answer"],
            difficulty=item.get("difficulty", "medium"),
        )
        for item in raw
    ]


# ---------------------------------------------------------------------------
# Core runner
# ---------------------------------------------------------------------------

# The system prompt constrains the model's behavior during the eval.
# This is a crucial part of eval design:
#   - Too loose → model gives verbose answers that are hard to grade
#   - Too strict → model can't express nuance or caveats
#   - Just right → model gives clear, gradeable answers
#
# Many real evals test DIFFERENT system prompts to see which produces
# the best results. That's called "prompt engineering evaluation."
EVAL_SYSTEM_PROMPT = """You are being evaluated on your knowledge and reasoning.
Answer each question as concisely as possible.
Give ONLY the answer — no explanations, no preamble, no caveats.
If the question contains a trick or false premise, point that out briefly."""


def run_single_question(
    client,
    model: str,
    question: EvalQuestion,
    strategy: GradingStrategy,
) -> EvalResult:
    """
    Run a single eval question through the full pipeline:
      1. Send question to model
      2. Get response
      3. Grade response
      4. Return structured result

    This function is the inner loop of any eval system. In a run of 1000 questions,
    this function executes 1000 times. That's why we track latency — if one question
    takes 30 seconds, you want to know.
    """
    start_time = time.time()

    # Step 1: Call the model
    # We use temperature=0 for reproducibility (see module docstring).
    # max_tokens=200 because we asked for concise answers — this is a safety net
    # to prevent runaway responses from burning through your API budget.
    response = client.messages.create(
        model=model,
        max_tokens=200,
        temperature=0,
        system=EVAL_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": question.question}],
    )

    model_response = response.content[0].text.strip()
    latency = time.time() - start_time

    # Capture token usage from the API response.
    # Every Anthropic API response includes a `usage` object with token counts.
    # This is what your bill is based on.
    usage = TokenUsage(
        input_tokens=response.usage.input_tokens,
        output_tokens=response.usage.output_tokens,
    )

    # Step 2: Grade the response
    # We pass the client through so that llm_as_judge can reuse the same
    # Bedrock-authenticated client instead of creating its own.
    grade_result = grade(
        model_response=model_response,
        expected_answer=question.expected_answer,
        strategy=strategy,
        original_question=question.question,
        client=client,
    )

    return EvalResult(
        question=question,
        model_response=model_response,
        grade_result=grade_result,
        latency_seconds=round(latency, 2),
        usage=usage,
    )


def run_eval(
    client,
    model: str,
    dataset_path: str,
    strategy: GradingStrategy,
) -> EvalRun:
    """
    Run a complete eval: load dataset, evaluate every question, return results.

    This is the main entry point for running an eval. It:
      1. Creates an API client
      2. Loads the dataset
      3. Iterates through every question
      4. Collects all results into an EvalRun

    The print statements provide real-time progress. In production, you'd use
    a proper progress bar (tqdm) or logging framework instead.
    """
    questions = load_dataset(dataset_path)

    eval_run = EvalRun(model=model, grading_strategy=strategy)

    print(f"\n{'='*60}")
    print(f"  EVAL RUN: {model}")
    print(f"  Dataset: {dataset_path} ({len(questions)} questions)")
    print(f"  Grading: {strategy.value}")
    print(f"{'='*60}\n")

    for i, question in enumerate(questions, 1):
        print(f"  [{i}/{len(questions)}] {question.id}: {question.question[:50]}...")

        result = run_single_question(client, model, question, strategy)
        eval_run.results.append(result)

        # Show immediate feedback — invaluable when debugging evals
        icon = "✓" if result.grade_result.score >= 0.5 else "✗"
        print(f"           {icon} Score: {result.grade_result.score} "
              f"({result.latency_seconds}s)")
        print(f"             Model said: {result.model_response[:80]}")
        print(f"             Reason: {result.grade_result.reason}")
        print()

    return eval_run
