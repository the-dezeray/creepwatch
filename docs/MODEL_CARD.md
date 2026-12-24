# Model card — CreepWatch 0.1

## Overview

| | |
|---|---|
| **Model** | Five-member `HistGradientBoostingClassifier` ensemble with Platt calibration |
| **Task** | Estimate a 90-day failure risk score for one InSAR monitoring point from causal ground-motion and rainfall features |
| **Decision layer** | Watch / Warning / Critical / No call + optional kinematic zero-crossing window; warnings confirm on two consecutive usable passes |
| **Training data** | Physics-based synthetic monitoring-point worlds only (no real event rows) |
| **Inputs** | 26 causal features derived from pixel-level InSAR displacement, pixel quality and antecedent rainfall |
| **Output** | Median calibrated probability + 10th/90th percentile across members; 90-day horizon |
| **Version / date** | 0.1 · December 2026 |
| **Licence** | Code MIT; data CC BY 4.0 (Grebby et al. 2020) |

## Intended use

- A transparent research prototype for triaging accelerating ground deformation at tailings dams.
- A causal-replay testbed for asking what public satellite data could have shown before a known failure (Brumadinho, 25 January 2019).
- A teaching/demonstration example of combining inverse-velocity physics, synthetic-world validation and calibrated ML.

## Out-of-scope and prohibited uses

- **Not** an operational early-warning or evacuation system. Real deployment requires geotechnical engineers, dam records, ground instrumentation (piezometers, inclinometers, radar), emergency plans and regulatory approval.
- **Not** a probability of failure in the field sense. Calibration reflects the synthetic prevalence, not the real base rate of tailings-dam failure.
- **Not** a stability, seepage or liquefaction model.
- **Not** a basis for ranking real dam safety or insurance risk without site-specific validation and sign conventions.
- **Not** intended to identify individuals; data contain no coordinates or personal data.

## Training data and labelling

- **Source of structure:** real data statistics inspire parameter ranges (12-day cadence, pixel counts 25–208, rainfall magnitudes and seasonality), but the model does not read Brumadinho or Sul Superior rows during training, calibration or threshold selection.
- **Failure worlds:** tertiary creep following the inverse-velocity law to a failure `t_f`, after secondary creep; 30–150 day acceleration duration, 2–10 days from last pass to failure.
- **Positive label:** failure within 90 days **and** tertiary creep has begun. Flat, pre-acceleration rows are labelled negative, so the model is not rewarded for firing before there is kinematic evidence.
- **Benign worlds:** consolidation, steady creep, seasonal + storm transients, decelerating logarithmic creep, measurement steps, plus common AR noise, outliers, missing passes and real rainfall features.
- **Exclusions:** warm-up rows (fewer than 8 prior passes) are excluded; rows failing the usability rule (fewer than 4 passes in 120 days, gap > 45 days, pixel SE > 3 mm) are not scored.
- **Splits:** 800+600 train scenarios, 300+250 calibration, 300+250 test (scenario-level disjoint seeds).

## Features

- **Kinematics:** local quadratic velocity/acceleration over 7 passes; linear slopes over 4, 6 and 10 passes; velocity changes and ratios; 75-day secant-rate change.
- **Inverse velocity:** slope, R², zero-crossing time and count for three smoothed velocity definitions (local quadratic, 4-pass slope, 6-pass slope).
- **Quality:** pixel agreement, pixel standard error, drift signal-to-noise.
- **Rainfall / season:** 14/30/60-day antecedent rain, wet-season flag.
- **Not used:** coordinates, location identity, absolute calendar time, future rows, Brumadinho rows, or Sul Superior rows.

## Evaluation

Held-out synthetic test set (6,572 rows; 300 failure worlds, 250 benign worlds; prevalence 27.4%):

| Metric | CreepWatch | Logistic regression | Inverse-velocity rule |
|---|---:|---:|---:|
| AUROC | 0.788 | 0.658 | 0.557 |
| Average precision | 0.550 | 0.348 | 0.319 |
| Brier | 0.158 | 0.194 | — |
| ECE (10 equal-count bins) | 0.021 | 0.052 | — |

Event-level results at the frozen policy (Watch 0.46 / Warning 0.51 / Critical 0.59, R² ≥ 0.60, zero-crossing 0–90 d):

| Event metric | Value |
|---|---:|
| Failure worlds with a confirmed warning (two consecutive passes) | 13.7% |
| Failure worlds with any Warning pass | 39.7% |
| Failure worlds with a confirmed Critical | 7.7% |
| Benign worlds with a confirmed false warning | 4.4% |
| Benign worlds with any false Warning pass | 21.2% |
| Benign worlds with a confirmed false Critical | 0.4% |
| Median lead time when confirmed | 14 days |

Reference: `artifacts/benchmark.json`, `docs/RESULTS.md`.

### Real-data case study (frozen model, no fitting)

- **Brumadinho Dam I:** first confirmed warning at P1 on **30 Nov 2018** (56 days before collapse); P6 confirms **5 Dec 2018** (51 days); P3 reaches **Critical (0.78)** on **17 Jan 2019** (8 days), with a zero-crossing window covering the actual collapse. P5 (Feb 2018) and P2 (Jul 2018) had single-pass warnings that were **not confirmed**.
- **Sul Superior:** no labels. X/Y/Z show transient elevated scores and confirmed warnings before the end of the window; W (opposite LOS direction) does not. Outcomes are unknown, so no accuracy claim is made.

## Limitations and risks

- **Single labelled failure.** Results on Brumadinho can illustrate plausibility but cannot establish generalisation.
- **Noisy data.** Real causal waveforms are much messier than hand-selected retrospective windows.
- **Low recall in hard synthetic worlds.** Many synthetic failures are slow, noisy or storm-masked and produce no confirmed warning. The tool is high-precision triage, not a safety guarantee.
- **Line-of-sight only.** No 3D decomposition, pore pressure, geometry, material properties or fragility curves.
- **Direction assumption.** Motion toward failure is configured as negative LOS. Other sites or points may deform oppositely (e.g., Sul Superior W) and need explicit sign handling.
- **Synthetic prevalence.** Risk values are not field probabilities; Watch is score-only while Warning/Critical also require a kinematic fit.
- **Schema dependence.** Input workbooks must follow the Mendeley layout; new sites need an adapter and sign configuration.
- **Automation bias.** Operators should treat alerts as reasons to investigate, never as reasons to skip engineering judgement.

## Ethical and safety notes

Brumadinho killed 270 people and caused severe environmental harm. This prototype should be presented with respect and without implying that it would have prevented the disaster. The threshold policy explicitly surfaces false positives and non-confirmed flags. No real-time or automated action is taken by the software.

## Maintenance and reproduction

- Deterministic seeds. `python -m creepwatch run` regenerates the synthetic cache (if missing), model, replays, benchmark and site data; `python -m pytest -q` runs 8 checks.
- Revisit retraining only with genuinely new labelled sites or prospective monitoring data. Re-tuning on the Brumadinho replay would invalidate the clean case-study claim.
- Dependencies: `numpy`, `pandas`, `scikit-learn`, `openpyxl`, `joblib`. No network access is needed at inference or site run time.
