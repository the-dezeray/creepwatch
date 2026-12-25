# Devpost submission copy — CreepWatch

**Challenge:** Global Innovation League — Computational Science Challenge 2026
**Track fit:** Scientific AI / Engineering Simulations / Real-World Impact

**Links:** `[REPO_URL]` · `[LIVE_DEMO_URL]` · `[VIDEO_URL]`

---

## Project title

**CreepWatch — From millimetres to lead time**

## Elevator pitch

A physics-informed ML early-warning prototype for tailings dams that replays real satellite InSAR and rainfall causally — and finds confirmed warning signals 56 and 51 days before the Brumadinho collapse, without ever training on Brumadinho.

## Inspiration

On 25 January 2019, Brumadinho Dam I collapsed in Minas Gerais, Brazil, releasing 11.7 million m³ of tailings and killing 270 people. Satellite radar had been watching the dam for 17 months. The deformation signal was there, in millimetres, buried in noise.

Most retrospective studies pick the final acceleration phase by eye. Operators cannot do that in real time. We wanted to build the less glamorous, more useful thing: a system that at every satellite pass asks only *“what is knowable today?”* and turns that into a transparent, uncertain, decision-ready signal.

## What it does

- **Causal replay console.** Scrub or play through Brumadinho from August 2017 to January 2019. At every decision date, all six monitoring points show only what was known on or before that pass: risk score with ensemble range, alert level, evidence drivers and, when credible, an inverse-velocity zero-crossing window.
- **Physics + ML risk score.** Twenty-six causal features (smoothed velocity and acceleration, displacement rates, pixel agreement/error, rainfall, and inverse-velocity fits at three smoothings) feed a five-member gradient-boosted ensemble trained only on physics-based synthetic worlds. Platt calibration gives a 90-day risk score and uncertainty band.
- **A decision layer, not just a number.** Watch is a prompt to look. Warning and Critical require both a high score **and** a credible inverse-velocity fit (slope < 0, R² ≥ 0.60, zero-crossing in 0–90 days). A warning is confirmed by two consecutive usable passes. Poor data gives “No call”, not false confidence.
- **Backtest and honesty.** The Brumadinho case is never used to fit, calibrate or choose thresholds. On held-out synthetic worlds the ensemble reaches AUROC 0.788 / AP 0.550 vs 0.557 / 0.319 for the physics rule and 0.658 / 0.348 for logistic regression. Noisy, slow synthetic failures are often missed: confirmed recall is 13.7% at a 4.4% benign confirmed-false-warning rate. We show that openly.
- **External check.** The frozen model is also replayed on Sul Superior (2017–2019), an unlabelled site with different deformation directions. We report what it says without pretending we can score it.

## What the replay finds at Brumadinho

- **P1 (dam wall centre):** first confirmed warning **30 November 2018 — 56 days before collapse**.
- **P6 (rear-centre of beach):** first confirmed warning **5 December 2018 — 51 days before collapse**.
- **P3 (rear-centre of beach):** **Critical, 0.78**, on its final pass **17 January 2019 — 8 days before collapse**. Its credible inverse-velocity fit placed the zero-crossing around 28 January 2019.
- **Not everything is right.** P5 (February 2018) and P2 (July 2018) produced single-pass warnings that never confirmed; the dashboard labels them as unconfirmed and the backtest counts only confirmed warnings for lead time.

## How we built it

- **Data engineering:** parsed the raw pixel-level workbooks into causal pass tables, pixel standard errors and spatial agreement; converted daily rainfall into 14/30/60-day antecedent sums. No coordinates are published, so layouts are clearly schematic.
- **Physics:** three causal smoothed-velocity definitions and inverse-velocity regressions (\(1/v\) against time; zero crossing at failure), with regression uncertainty windows.
- **Synthetic worlds:** a vectorised simulation of tertiary creep, consolidation, steady creep, storm transients, decelerating creep, steps, outlier passes, AR noise and real rainfall patterns — 1,400 training worlds, 550 calibration, 550 test.
- **ML:** scikit-learn `HistGradientBoostingClassifier` ensemble, scenario-level splits, Platt calibration, permutation importance, and threshold selection on calibration worlds only.
- **Frontend:** a self-contained, desktop-style monitoring console (title bar, icon tab strip, docked workspace, status bar) built with vanilla JS, vendored Chart.js, an inline Lucide icon sprite and self-hosted IBM Plex fonts. Strict CSP, no backend, no trackers and no network calls at runtime.
- **Reproducibility:** one command `python -m creepwatch run` rebuilds synthetic data, model, benchmark, replays and `site/data.js`; 8 pytest checks cover causality, kinematics, policy and payload consistency.

## Challenges

- **Raw InSAR is noisy.** A causal replay cannot use hand-picked final phases or future passes. Local quadratic smoothing, multi-width slopes and a kinematic gate were needed before the signal became useful.
- **Synthetic benchmarks are humbling.** Storm transients look like the start of tertiary creep. Our model is deliberately calibrated for a high-precision triage role rather than claiming a high recall it cannot support.
- **Avoiding leakage.** Brumadinho and Sul Superior are excluded from training, calibration and threshold selection; thresholds and the gate are fixed on synthetic calibration worlds before the real replay is run. The test caught exactly this: a bug where pixel agreement had the wrong sign under the LOS convention, found by checking real features against the feature definition rather than tuning on the case.
- **Explaining without over-claiming.** Evidence bars compare features with synthetic benign worlds; they are not causal attributions.

## What we learned

- Causal early warning is a different problem from retrospective back-analysis; both are useful, but conflating them overstates what operators could have known.
- A refused call (“No call”, “no credible fit”) is a product feature.
- Calibration and threshold policy matter more than squeezing another 0.01 of AUROC.

## What's next

1. Adapt the loader and sign convention for other InSAR providers and sites, and add prospective validation with geotechnical records.
2. Extend the model to spatially distributed pixels and multi-track fusion with uncertainty.
3. Evaluate with dam operators and regulators: what false-alarm rate and lead time would make a triage tool useful in practice?
4. Add 3D displacement decomposition, rainfall infiltration proxies and pore-pressure data where available.

## Built with

Python, numpy, pandas, scikit-learn, openpyxl, joblib, JavaScript, Chart.js, Lucide icons, HTML/CSS, pytest, Git.

## Data and credits

Data: Grebby et al. (2020), Mendeley Data, DOI 10.17632/pf9x7375vd.1, CC BY 4.0. Paper: Grebby et al. (2021), *Communications Earth & Environment* 2, 2. Code: MIT. Chart.js: MIT. Lucide icons: ISC. Fonts: SIL OFL.

**Research prototype only — not an operational warning system.**
