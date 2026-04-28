# 3-Way Comparison: Haiku 4.5 vs Sonnet 3.7 vs Opus 4.6

**Date:** 2026-04-28
**Dataset:** 30 questions (15 easy/medium + 15 hard)
**Grading:** contains

## Overall Metrics

| Metric            |     Haiku |    Sonnet |      Opus |
|-------------------|-----------|-----------|-----------|
| Accuracy          |    86.7%  |    93.3%  |    96.7%  |
| Avg latency       |    2.10s  |    1.52s  |    2.41s  |
| Total cost        | $0.004189 | $0.011127 | $0.066285 |
| Cost per question | $0.000140 | $0.000371 | $0.002210 |
| **Cost multiplier** |   **1.0x** |   **2.7x** |  **15.8x** |

## The Key Table: Category Breakdown

| Category   | Haiku  | Sonnet | Opus   | Winner |
|------------|--------|--------|--------|--------|
| geography  | 100.0% | 100.0% | 100.0% | TIE    |
| science    | 100.0% | 100.0% | 100.0% | TIE    |
| math       | 100.0% | 100.0% | 100.0% | TIE    |
| history    |  66.7% | 100.0% | 100.0% | Sonnet |
| **trick**  |  60.0% |  80.0% | **100%** | **Opus** |
| **reasoning** | **100%** | **100%** | 75.0% | **Haiku!** |
| **logic**  |  66.7% |  66.7% | **100%** | **Opus** |
| spatial    | 100.0% | 100.0% | 100.0% | TIE    |
| wordplay   | 100.0% | 100.0% | 100.0% | TIE    |

## Difficulty Breakdown

| Difficulty | Haiku  | Sonnet | Opus   |
|------------|--------|--------|--------|
| easy       | 100.0% | 100.0% | 100.0% |
| medium     |  66.7% | 100.0% | 100.0% |
| hard       |  83.3% |  88.9% |  94.4% |

## Surprising Findings

1. **Opus solved logic_1** — the box puzzle that both Haiku AND Sonnet failed.
   Opus said "Both (apples and oranges)" — the correct answer.
   This is where top-tier reasoning shines.

2. **Opus caught trick_hard_2** — "How many birthdays?" Opus said "One. Everyone
   has only one birthday" while Haiku and Sonnet both just said "1" (grader missed it).

3. **Opus LOST on reasoning** — 75% vs Haiku/Sonnet's 100%. It said "His own son"
   instead of "his son" for reason_hard_2. This is a grader false negative
   ("his own son" doesn't contain "his son" because of the extra "own").

4. **Cost is dramatic** — Opus is 15.8x more expensive than Haiku for 10% more accuracy.
   At 30K questions/month: $4.19 (Haiku) vs $66.29 (Opus).

## Cost-Per-Accuracy-Point

| Model  | Cost/30q | Accuracy | Cost per % point |
|--------|----------|----------|------------------|
| Haiku  | $0.0042  |   86.7%  | $0.000048/point  |
| Sonnet | $0.0111  |   93.3%  | $0.000119/point  |
| Opus   | $0.0663  |   96.7%  | $0.000686/point  |

Each additional percentage point costs dramatically more as you move up the model ladder.

## Grader Issues Found (cumulative)

- `hist_3`: "Ancient Egypt" → grader false negative (Haiku correct, penalized)
- `trick_hard_2`: "1" vs "one" → grader false negative (Haiku/Sonnet correct, penalized)
- `reason_hard_2`: "His own son" vs "his son" → grader false negative (Opus correct, penalized)
- `logic_1`: Only Opus got this right — confirms it's genuinely harder, not a grader issue
