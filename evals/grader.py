"""
Grading module — the heart of any eval system.

=== What is a Grader? ===

A grader takes two things:
  1. The model's actual response
  2. The expected (correct) answer

...and returns a score (0.0 to 1.0) indicating how correct the response was.

=== Why do we need different grading strategies? ===

Consider these two model responses to "What is the capital of France?":
  - "Paris"              → clearly correct
  - "The capital is Paris, a beautiful city on the Seine."  → also correct!

A naive string comparison ("Paris" == "The capital is Paris...") would fail on the
second one. That's why real eval systems use multiple grading strategies:

  1. EXACT MATCH  — Simplest. Lowercase both strings and compare.
                    Fast and deterministic, but brittle.

  2. CONTAINS     — Check if the expected answer appears anywhere in the response.
                    More forgiving, but can produce false positives
                    (e.g., "Paris is NOT the capital" would still match "Paris").

  3. LLM-AS-JUDGE — Use another LLM call to judge whether the response is correct.
                    Most flexible and closest to human judgment, but:
                    - Costs money (extra API call per question)
                    - Introduces its own biases
                    - Is non-deterministic (may grade differently on re-run)

Each strategy trades off between precision, recall, cost, and determinism.
In production eval systems, you'll often combine multiple strategies.
"""

from dataclasses import dataclass
from enum import Enum

class GradingStrategy(Enum):
    """
    The available grading strategies.

    When building your own evals, choosing the right grading strategy is one of
    the most important decisions. The wrong strategy can make a good model look
    bad (too strict) or a bad model look good (too lenient).
    """

    EXACT_MATCH = "exact_match"
    CONTAINS = "contains"
    LLM_AS_JUDGE = "llm_as_judge"


@dataclass
class GradeResult:
    """
    The outcome of grading a single eval question.

    Attributes:
        score: Float between 0.0 (completely wrong) and 1.0 (completely correct).
               We use floats instead of booleans because some grading strategies
               support partial credit (e.g., "mostly correct" = 0.7).
        reason: Human-readable explanation of why this score was given.
                Critical for debugging — when an eval fails, you need to know
                whether the MODEL was wrong or the GRADER was wrong.
    """

    score: float
    reason: str


def grade_exact_match(model_response: str, expected_answer: str) -> GradeResult:
    """
    Strategy 1: Exact Match (case-insensitive, whitespace-trimmed).

    This is the simplest and most common grading strategy.

    Pros:
      - Deterministic: same input always gives same score
      - Fast: no API calls needed
      - Free: no cost per evaluation

    Cons:
      - Brittle: "Paris" matches but "The capital is Paris" does not
      - No partial credit: it's all-or-nothing

    Best for: Short factual answers (numbers, single words, codes like "Au").
    """
    model_clean = model_response.strip().lower()
    expected_clean = expected_answer.strip().lower()

    if model_clean == expected_clean:
        return GradeResult(score=1.0, reason="Exact match")

    return GradeResult(
        score=0.0,
        reason=f"No exact match: expected '{expected_clean}', got '{model_clean}'",
    )


def grade_contains(model_response: str, expected_answer: str) -> GradeResult:
    """
    Strategy 2: Contains — check if expected answer appears in the response.

    This handles the common case where models give verbose answers:
      Expected: "Paris"
      Model says: "The capital of France is Paris."
      → Score: 1.0 (Paris is contained in the response)

    Pros:
      - Still deterministic and free
      - Handles verbose model responses gracefully

    Cons:
      - False positives: "Paris is NOT the capital" would score 1.0
      - Order doesn't matter: can't distinguish "A before B" vs "B before A"

    Best for: When you expect the answer to appear as a substring in a longer response.
    """
    model_clean = model_response.strip().lower()
    expected_clean = expected_answer.strip().lower()

    if expected_clean in model_clean:
        return GradeResult(score=1.0, reason=f"Response contains '{expected_clean}'")

    return GradeResult(
        score=0.0,
        reason=f"Response does not contain '{expected_clean}'",
    )


def grade_llm_as_judge(
    model_response: str,
    expected_answer: str,
    original_question: str,
    client=None,
    judge_model: str = "us.anthropic.claude-haiku-4-5-20251001-v1:0",
) -> GradeResult:
    """
    Strategy 3: LLM-as-Judge — use a second LLM call to evaluate correctness.

    This is the most powerful grading strategy. Instead of rigid string matching,
    we ask another LLM: "Is this response correct given the expected answer?"

    The judge LLM can understand:
      - Paraphrases: "12" == "twelve" == "a dozen"
      - Context: "Roosters don't lay eggs" ≈ "The question is invalid because..."
      - Partial credit: "Almost right but missing a key detail" → 0.5

    Pros:
      - Closest to human judgment
      - Handles creative/varied responses
      - Can give partial credit with explanations

    Cons:
      - Costs money (one extra API call per graded question)
      - Non-deterministic (may give different scores on re-run)
      - Slower (network round-trip)
      - The judge itself can be wrong (who grades the grader?)

    This is the strategy used by most serious eval frameworks (OpenAI Evals, Braintrust, etc.)
    for open-ended questions.

    NOTE: We use Claude Haiku as the judge here — it's cheap and fast. In production,
    you'd want to validate that your judge model agrees with human raters on a sample.
    """
    if client is None:
        raise ValueError("client is required for llm_as_judge strategy")

    judge_prompt = f"""You are an evaluation judge. Your job is to determine if a model's
response correctly answers the question.

Question: {original_question}
Expected answer: {expected_answer}
Model's response: {model_response}

Evaluate the model's response. Consider:
1. Is the core answer correct, even if phrased differently?
2. Does the response demonstrate understanding of the question?
3. For trick questions, did the model catch the trick?

Respond in EXACTLY this format (no other text):
SCORE: <number between 0.0 and 1.0>
REASON: <one-line explanation>"""

    response = client.messages.create(
        model=judge_model,
        max_tokens=150,
        messages=[{"role": "user", "content": judge_prompt}],
    )

    response_text = response.content[0].text.strip()

    # Parse the judge's response into a score and reason.
    # This is a fragile parser — production systems use structured output (tool_use)
    # or more robust parsing. We keep it simple here for clarity.
    score = 0.0
    reason = "Could not parse judge response"

    for line in response_text.split("\n"):
        line = line.strip()
        if line.startswith("SCORE:"):
            try:
                score = float(line.split(":", 1)[1].strip())
                score = max(0.0, min(1.0, score))  # Clamp to [0, 1]
            except ValueError:
                score = 0.0
        elif line.startswith("REASON:"):
            reason = line.split(":", 1)[1].strip()

    return GradeResult(score=score, reason=reason)


def grade(
    model_response: str,
    expected_answer: str,
    strategy: GradingStrategy,
    original_question: str = "",
    client=None,
    judge_model: str = "us.anthropic.claude-haiku-4-5-20251001-v1:0",
) -> GradeResult:
    """
    Unified grading entry point — routes to the appropriate strategy.

    This pattern (a single function that dispatches to strategy-specific functions)
    is common in eval systems. It lets callers switch strategies without changing
    their code — just pass a different GradingStrategy enum value.
    """
    if strategy == GradingStrategy.EXACT_MATCH:
        return grade_exact_match(model_response, expected_answer)
    elif strategy == GradingStrategy.CONTAINS:
        return grade_contains(model_response, expected_answer)
    elif strategy == GradingStrategy.LLM_AS_JUDGE:
        return grade_llm_as_judge(
            model_response, expected_answer, original_question,
            client=client, judge_model=judge_model,
        )
    else:
        raise ValueError(f"Unknown grading strategy: {strategy}")
