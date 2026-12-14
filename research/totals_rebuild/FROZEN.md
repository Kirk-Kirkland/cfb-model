Frozen before the 2025-26 test was run (2026-12-14):
- Target: actual total - OPENING line (median across books). Weeks 3+, FBS vs FBS.
- Features: no observed weather; open-line info only (no closing line, no line move).
- Model: HistGradientBoosting depth 2, 100 iterations, lr 0.03, min_samples_leaf 60, l2 1.0, seed 0.
- Training target demeaned by season (no league-wide over/under lean is bet).
- Train on 2021-2024. Bet when |prediction| >= 85th percentile of |training predictions|.
- Test: 2025 and 2026, run once. Report: corr, slope, MAE vs line, record at the open,
  same bets graded at the close, and line movement toward the pick (CLV).
- Pass bar (from PAPER2027.md spirit): positive slope by >= 1 SE on all test games AND
  bets above 52.4% at the open. Anything else = fail.
