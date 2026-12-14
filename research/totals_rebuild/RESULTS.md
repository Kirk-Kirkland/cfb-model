# Totals rebuild: out-of-sample result (2026-12-14)

## Setup

The rules in FROZEN.md were written before the test ran.

| Item | Detail |
|---|---|
| Target | Actual total minus the **opening** line (median across books). |
| Train | 2021-2024. |
| Settings | Chosen on 2023 and 2024 validation only. |
| Test | 2025-2026, run once. |
| Guards | Every feature uses only earlier weeks. No old-model output, no end-of-season ratings, no closing line, no observed weather. Year-wide over/under lean removed from training. |

## Result: FAIL by the pre-set bar

| Test year | Games | Corr | Slope | Line miss | Model miss | Bets (at open) | At close | Avg CLV |
|---|---|---|---|---|---|---|---|---|
| 2025 | 664 | +0.026 | +0.28 | 12.37 | 12.35 | 50-33 (60.2%) | 50-33 | -0.10 |
| 2026 | 675 | -0.029 | -0.33 | 12.63 | 12.73 | 36-27 (57.1%) | 36-28 | -0.03 |
| **Pooled** | 1,339 | -0.002 | -0.02 (se 0.30) | | | **86-60 (58.9%)** | | |

The bar required a positive all-games slope by at least one standard error AND
better than 52.4% at the open. The record cleared 52.4%. The slope did not: it
was zero.

## Why the 86-60 is not trusted

1. **No signal across all games.** Over all 1,339 test games, the model's
   predictions had zero relationship with results (corr -0.002).
2. **No market agreement.** The line did not move toward the picks: 65 toward
   and 68 away, average CLV slightly negative. A real edge on openers usually
   shows up as the market moving your way.
3. **The runner-up settings broke even.** Checked after the fact, never used
   to choose anything: ridge alpha 3000 went 99-90 (52.4%) and alpha 10000 went
   92-86 (51.7%), both with corr about 0.
4. **The sample is small.** 146 bets at 58.9% is about 1.6 standard errors
   above break-even. That is the kind of run luck produces.

## Conclusion

With public team stats, no version of this model beat the opening or closing
total out of sample. The market already prices what these stats know.
