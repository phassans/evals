# Prompt Engineering Eval Results

**Date:** 2026-04-28
**Model:** Haiku 4.5 (fixed — only the prompt changes)
**Grading:** contains
**Questions:** 30

## Overall Results

| Prompt           | Accuracy | Avg Latency | Cost     | Avg Output Tokens |
|------------------|----------|-------------|----------|-------------------|
| **concise**      | **90.0%** | 2.01s      | $0.0053  | 19.0              |
| chain_of_thought | 86.7%    | 26.03s      | $0.0141  | 76.7              |
| expert           | 86.7%    | 1.74s       | $0.0031  | 6.1               |
| one_word         | 56.7%    | 1.69s       | $0.0024  | 5.2               |

**Winner: concise** — the simplest prompt wins overall AND on hard questions.

## Key Findings

### 1. "one_word" is a disaster (56.7%)
Forcing the model to answer in one word makes it impossible to:
- Explain trick questions ("You don't bury survivors" → "Nowhere")
- Give multi-word answers ("Pacific Ocean" → "Pacific" — fails contains grading)
- Include units ("$0.05" → "0.05" — fails contains)
- Reference people ("Neil Armstrong" → "Armstrong" — fails)

**Lesson:** Over-constraining the output format kills accuracy.

### 2. "chain_of_thought" is overrated here (86.7%)
Despite the hype, "think step by step" actually HURT performance:
- It was 13x slower (26s vs 2s) due to generating verbose reasoning
- It cost 2.6x more ($0.014 vs $0.005) due to more output tokens
- It LOST on trick_hard_3: "If you take away 2 apples, how many do you have?"
  Chain-of-thought overthought it and said "1" instead of "2"
- It LOST on logic_3 (river crossing) — verbose reasoning led to wrong count

**Lesson:** Chain-of-thought helps on some reasoning tasks but can cause
overthinking on trick questions where the intuitive answer is correct.

### 3. "expert" matches chain_of_thought but is 15x faster (86.7%)
The "expert" prompt ("you're a world-class expert, watch for tricks") got the
same accuracy as chain_of_thought but:
- 15x faster (1.74s vs 26s)
- 4.5x cheaper ($0.003 vs $0.014)
- Used 12x fewer output tokens (6.1 vs 76.7)

**Lesson:** You can prime the model for careful thinking without asking it to
show its work. The "expert" frame activates careful reasoning implicitly.

### 4. "concise" wins because it matches the grader (90.0%)
The concise prompt produces short answers that the `contains` grader handles well.
The other prompts produce verbose answers where the expected string might not
appear in the exact format the grader expects.

**Lesson:** Your prompt and grading strategy are coupled. If you use `contains`
grading, you want concise answers. If you use `llm_as_judge`, verbosity matters less.

## The 13 Disagreements

Most interesting cases where prompts produced different results:

- **trick_1** ("subtract 5 from 25"): chain_of_thought was the ONLY one that caught
  the trick. Concise, one_word, and expert all said "5".
- **trick_hard_3** ("take away 2 apples"): chain_of_thought OVERTHOUGHT it and got
  it wrong. Concise and expert got it right intuitively.
- **logic_1** (mislabeled boxes): concise and chain_of_thought got it right,
  expert and one_word failed.

## Cost Analysis

At 30K questions/month:
- concise: $5.35/month
- chain_of_thought: $14.13/month (2.6x more for less accuracy)
- expert: $3.14/month (cheapest viable option)
- one_word: $2.40/month (cheapest but unusable accuracy)
