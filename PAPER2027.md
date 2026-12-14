# 2027 paper test

**Registered 2026-12-14, before any 2027 game.**
**Nothing in this file may be edited after that date except to append results.**

## Why

2026 live: the official Top 5 went 24-30 (-8.18 units) and the full card went 107-119
(-21.7 units). The losing record was not the main problem. On all 618 FBS games:

| | 2026 |
|---|---|
| Model's average miss on totals | 12.84 |
| DraftKings line's average miss | 12.26 |
| Slope of (actual - line) on (model - line) | -0.21 (se 0.16) |
| Model total minus line, on average | +1.63 |

The line was more accurate than the model, and the model's disagreements with the
line did not point the right way. The Top 5 was choosing the model's largest
disagreements, which were mostly its largest errors. Every total was also pulled
toward the middle: on lines of 62+ the model sat 5.4 below the line and games
finished 6.1 above it.

Rules tried on 2026 after the fact (none adopted, all too small or fit to the
same season): flipping the trend flag, banning 60+ lines, capping edges at 4-6,
betting DraftKings or the best US number when it sat 0.5-2 points off Pinnacle's
fair total at the earliest snapshot (79-89 and 173-183 at 0.5+).

## What changed for 2027 (shipped 2026-12-14)

1. **Paper mode.** Every card is labeled a paper card. Nothing is a bet.
2. **One official card.** The Monday freeze in `data/early` is the official record,
   graded exactly as posted. Later runs refresh lines and weather only.
3. **No market input in the model total.** The blowout term uses the model's own
   margin, not the DraftKings spread.
4. **Level correction.** The model's average miss on games already played this
   season is subtracted, weighted n / (n + 300). Uses final scores only.
5. **All-games scorecard** in `docs/record.json` (`scorecard`): model miss, line
   miss, and slope over every FBS game, not just picks.

## The test

Judged on all FBS games from week 4 on, from `scorecard`:

- **Pass:** slope above zero by at least one standard error, AND the model's
  average miss no worse than the line's.
- **Fail:** slope at or below zero after week 10 (roughly 400 games).

Win-loss on the Monday 5 is shown but does not decide anything: about 60 picks
cannot separate 53% from 50%.

If it passes, real money returns at half a unit with the same rules. If it fails,
the totals model is retired as a betting tool and the pipeline stays for tracking.

## Two ways this gets ruined

1. Changing the model mid-season and grading the result as the same test.
2. Calling it early on a hot or cold month.

## Results

*(appended, never edited)*

| Through week | Games | Model miss | Line miss | Slope (se) |
|---|---|---|---|---|
| | | | | |
