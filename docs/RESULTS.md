# CreepWatch results (auto-generated)

Regenerate with `python -m creepwatch run`.

## Frozen policy

- Watch: score ≥ **0.46** (score only; a prompt to look).
- Warning: score ≥ **0.51** **and** a credible inverse-velocity fit (n ≥ 4, slope < 0, R² ≥ 0.60, zero-crossing in 0–90 days).
- Critical: score ≥ **0.59** with the same kinematic gate.
- A point confirms a warning on **2 consecutive usable passes** at Warning or Critical.
- Thresholds chosen on synthetic calibration worlds for ≤ 8% confirmed false warnings per point-record (Warning) and ≤ 2% (Critical).

## Synthetic benchmark (held-out test worlds)

6,572 pass rows · 300 failure worlds · 250 benign worlds · prevalence 27.4%

| Method | AUROC | Average precision | Brier | ECE |
|---|---:|---:|---:|---:|
| Inverse-velocity rule (no learning) | 0.557 | 0.319 | — | — |
| Logistic regression | 0.658 | 0.348 | 0.194 | 0.052 |
| CreepWatch ensemble | 0.788 | 0.550 | 0.158 | 0.021 |

Event-level behaviour on test worlds (confirmed = two consecutive Warning/Critical passes):

- Confirmed warning recall across failure worlds: **13.7%**
- Any Warning pass across failure worlds: **39.7%**
- Confirmed false-warning rate across benign worlds: **4.4%**
- Any false-warning pass across benign worlds: **21.2%**
- Median lead time when confirmed: **14 days**

The synthetic worlds deliberately include slow, noisy and storm-like failures. The detector is a high-precision triage tool, not a complete early-warning guarantee.

## Brumadinho causal replay

| Point | First flag | Confirmed warning | Lead to 25 Jan 2019 | Peak score (level) | Final score (level) |
|---|---|---|---:|---|---|
| P1 · Dam wall centre | 2018-11-18 | 2018-11-30 | 56 days | 0.56 (Warning) | 0.12 (No alert) |
| P2 · Front of beach | 2018-07-09 | — | — | 0.72 (Critical) | 0.26 (No alert) |
| P3 · Rear-centre of beach | 2019-01-05 | 2019-01-17 | 8 days | 0.78 (Critical) | 0.78 (Critical) |
| P4 · Right toe of dam wall | — | — | — | 0.71 (Watch) | 0.51 (Watch) |
| P5 · Front of beach (toe) | 2018-02-08 | — | — | 0.75 (Critical) | 0.44 (No alert) |
| P6 · Rear-centre of beach | 2018-11-23 | 2018-12-05 | 51 days | 0.70 (Warning) | 0.05 (No alert) |

First confirmed dam-level warning: **2018-11-30** at **P1** (score 0.56).

## Sul Superior (external check, no labels)

| Point | Peak score (date, level) | Final score (level) | First Warning pass |
|---|---|---|---|
| W · Point W | 0.47 (2018-11-30, Watch) | 0.01 (No alert) | — |
| X · Point X | 0.67 (2019-01-05, Critical) | 0.29 (No alert) | 2018-02-03 |
| Y · Point Y | 0.78 (2018-11-18, Critical) | 0.18 (No alert) | 2018-11-18 |
| Z · Point Z | 0.68 (2018-02-03, Critical) | 0.17 (No alert) | 2018-02-03 |

Sul Superior has no failure label in this window. Point W moves in the opposite line-of-sight direction; do not read its low score as stability.
