# Comparison Results: Haiku 4.5 vs Sonnet 3.7

**Date:** 2026-04-28
**Dataset:** 30 questions (15 easy/medium + 15 hard)
**Grading:** contains

## Overall Metrics

| Metric            |     Haiku |    Sonnet |
|-------------------|-----------|-----------|
| Accuracy          |    86.7%  |    93.3%  |
| Mean score        |    0.867  |    0.933  |
| Avg latency       |    2.03s  |    1.31s  |
| Total cost        | $0.004189 | $0.011172 |
| Cost per question | $0.000140 | $0.000372 |
| Cost multiplier   |     1.0x  |     2.7x  |

## Category Breakdown

| Category   | Haiku  | Sonnet | Winner |
|------------|--------|--------|--------|
| geography  | 100.0% | 100.0% | TIE    |
| science    | 100.0% | 100.0% | TIE    |
| math       | 100.0% | 100.0% | TIE    |
| history    |  66.7% | 100.0% | Sonnet |
| trick      |  60.0% |  80.0% | Sonnet |
| reasoning  | 100.0% | 100.0% | TIE    |
| logic      |  66.7% |  66.7% | TIE    |
| spatial    | 100.0% | 100.0% | TIE    |
| wordplay   | 100.0% | 100.0% | TIE    |

## Difficulty Breakdown

| Difficulty | Haiku  | Sonnet | Winner |
|------------|--------|--------|--------|
| easy       | 100.0% | 100.0% | TIE    |
| medium     |  66.7% | 100.0% | Sonnet |
| hard       |  83.3% |  88.9% | Sonnet |

## Head-to-Head

- Both passed: 26/30 (use Haiku — cheaper, same result)
- Haiku failed, Sonnet passed: 2/30 (cost of downgrading)
- Both failed: 2/30 (neither handles these)

## Key Findings

1. **Hard questions barely separated them** — Haiku 83.3% vs Sonnet 88.9% on hard
2. **Both nailed** the bat-and-ball problem, widget machine, reasoning puzzles, dead lion trick
3. **Sonnet's real wins:** trick question wordplay (trick_1) and slightly better phrasing (hist_3)
4. **Both failed:** logic_1 (debatable expected answer) and trick_hard_2 (grader bug: "1" != "one")
5. **Cost verdict:** Sonnet is 2.7x more expensive for 6.7% more accuracy

## Grader Issues Found

- `hist_3`: "Ancient Egypt" scored 0 but is correct — `contains` too strict ("Ancient Egyptians")
- `trick_hard_2`: Both models said "1" but expected "one" — grader false negative
- `logic_1`: Expected "both" but "Apples" might be correct depending on interpretation
