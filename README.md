# CreepWatch

**From millimetres to lead time.** A physics-informed, causal early-warning prototype for tailings dams, built from real satellite InSAR and rainfall data.

> **Research prototype — not an operational warning system.** See [Limits](#limits-and-honesty) before reading any number as a field probability.

CreepWatch asks a simple question of a dam's satellite record: *what could have been known, and when?* It turns noisy, millimetre-scale line-of-sight displacement into a calibrated 90-day risk score, corroborates warnings with an inverse-velocity (tertiary-creep) fit, and replays history one satellite pass at a time.

The primary case study is **Brumadinho Dam I**, which collapsed on **25 January 2019**. The model never saw a Brumadinho row during training, calibration or threshold selection.

![CreepWatch causal replay workspace](docs/screenshots/02-replay.png)
*Replay workspace at the final available pass (22 January 2019). P3, last observed on 17 January, is Critical at 0.78; its inverse-velocity zero-crossing window covers the actual collapse.*

---

## What the causal replay finds

| Brumadinho point | First warning pass | Confirmed warning | Lead time to 25 Jan 2019 | Peak level |
|---|---|---|---:|---|
| **P1** · Dam wall centre | 18 Nov 2018 | **30 Nov 2018** | **56 days** | Warning (0.56) |
| **P2** · Front of beach | 9 Jul 2018 | — (single pass only) | — | Critical (0.72, not confirmed) |
| **P3** · Rear-centre of beach | 5 Jan 2019 | **17 Jan 2019** | **8 days** | Critical (0.78) |
| **P4** · Right toe of dam wall | — | — | — | Watch (0.71) |
| **P5** · Front of beach (toe) | 8 Feb 2018 | — (single pass only) | — | Critical (0.75, not confirmed) |
| **P6** · Rear-centre of beach | 23 Nov 2018 | **5 Dec 2018** | **51 days** | Warning (0.70) |

- The **first confirmed dam-level warning** is **30 November 2018 at P1**, 56 days before the collapse. P6 independently confirms on 5 December 2018 (51 days).
- On its final available pass (**17 January 2019**), P3 reaches **Critical, score 0.78**, and its inverse-velocity fit places the zero-crossing at about 11 days later (28 January 2019) with a 90% regression window of 23 December–4 March. The collapse happened eight days after that pass.
- The record is noisy and not every flag is right: P5 (February 2018) and P2 (July 2018) produced single-pass warnings that never confirmed, and several points later recovered. Single-pass flags are shown as **not confirmed**; the lead table only counts confirmed warnings.
- All of this is **causal**: at each decision date, every feature uses only passes dated on or before that date.

### Synthetic stress-test benchmark

Physics-based synthetic worlds are used for training, calibration and threshold selection; 6,572 held-out test rows come from 300 failure worlds and 250 benign worlds (slow/noisy failures, storm transients, consolidation, decelerating creep, measurement steps).

| Method | AUROC | Average precision | Brier | ECE |
|---|---:|---:|---:|---:|
| Inverse-velocity rule (no learning) | 0.557 | 0.319 | — | — |
| Logistic regression (same features) | 0.658 | 0.348 | 0.194 | 0.052 |
| **CreepWatch ensemble** | **0.788** | **0.550** | **0.158** | **0.021** |

![CreepWatch validation workspace](docs/screenshots/03-backtest.png)
*Validation workspace: confirmed warnings and lead times, frozen-policy benchmark, calibration curve, event-level rates and feature importance.*

At the frozen policy on the synthetic test worlds: **13.7%** of failure worlds produced a confirmed warning before the event, **39.7%** produced at least one Warning pass, **4.4%** of benign worlds produced a confirmed false warning, and the median lead time when confirmed was **14 days**. CreepWatch is a high-precision triage tool, not a guarantee: slow or quiet failures are often missed, exactly as the synthetic benchmark admits.

### External check: Sul Superior

Sul Superior (4 points, 2017–2019) is scored with the frozen model but **no outcome labels**. Its points X, Y and Z show transient Watch/Critical-level scores, while W moves in the opposite line-of-sight direction and should not be read as stable without a site-specific sign convention. We report what the model says and do not score it.

---

## How it works

1. **Observe.** Each workbook sheet is one monitoring point. Pixel-level InSAR is reduced to a robust centre, pixel standard error and spatial agreement over the last three intervals; daily rainfall becomes 14/30/60-day antecedent sums.
2. **Physics.** Causal smoothed velocities, acceleration and inverse-velocity fits at three smoothings. In tertiary creep, \(1/v(t)\) falls roughly linearly to zero at failure: \(t_f = t_0 - b_0 / b_1\) (Voight, 1988; Fukuzono, 1985).
3. **Synthetic worlds.** A data-generating process covering tertiary creep toward failure and benign lookalikes (consolidation, steady creep, storm transients, decelerating creep, steps, noise, gaps) trains a five-member gradient-boosted ensemble. Probabilities are Platt-calibrated on held-out synthetic calibration worlds.
4. **Decide.** Score thresholds are selected on synthetic calibration worlds only:
   - **Watch** ≥ 0.46 — score only, a prompt to look.
   - **Warning** ≥ 0.51 **and** a credible inverse-velocity fit (n ≥ 4, slope < 0, R² ≥ 0.60, zero-crossing in 0–90 days).
   - **Critical** ≥ 0.59 with the same kinematic gate.
   - A point **confirms** a warning on **two consecutive usable passes** at Warning or Critical. Too little recent data gives **No call**, not a confident zero.

The front end is one desktop-style console inside a single window: a title bar, an icon tab strip (**Replay**, **Validation**, **Method**), a contextual document bar, and a bottom status bar. The Replay workspace shows the causal pass timeline, monitoring-point list and schematic, selected-point evidence and kinematic timing window, two annotated charts, and confirmed-warning milestones; Validation holds the lead table, benchmark, calibration and feature-importance charts plus the Sul Superior external check; Method holds the alert policy, formula and limits.

---

## Quick start

Requires Python 3.11+ (tested on 3.14) and no network after installation.

```bash
# from the project root (in the workspace where this was built: cd dev)
pip install -e .
python -m creepwatch run      # data → synthetic worlds → 5-member model → replays → artifacts → site/data.js
python -m pytest -q           # 8 checks: data integrity, causality, kinematics, policy, built payload
cd site && python -m http.server 8000   # open http://localhost:8000
```

`python -m creepwatch run` takes about two minutes on a laptop CPU. The synthetic worlds are cached under `artifacts/cache/` after the first run; use `--force-synthetic` to regenerate them. Only standard scientific Python packages are needed: `numpy`, `pandas`, `scikit-learn`, `openpyxl`, `joblib`. The static site vendors Chart.js and self-hosts its fonts, so it runs offline.

---

## Repository map

```
dev/
  pyproject.toml
  creepwatch/
    data.py          # raw workbooks -> causal pass tables, pixel summaries, rainfall
    features.py      # causal kinematics, three inverse-velocity fits, kinematic gate
    synthetic.py     # physics-based failure and benign worlds
    model.py         # ensemble, Platt calibration, threshold selection, evaluation
    build_site.py    # causal replay + summaries + evidence bars + site/data.js
    pipeline.py      # one-command build and auto-generated results
    cli.py           # python -m creepwatch run
  tests/test_creepwatch.py
  data/raw/          # the five unmodified CC BY 4.0 workbooks + manifest.json
  data/README.md     # provenance, licence, column semantics
  artifacts/         # model.joblib, benchmark.json, replay_summary.json, cache/
  docs/              # RESULTS.md (auto), METHOD.md, MODEL_CARD.md, DEVPOST.md, PITCH_SCRIPT.md
  site/              # index.html, styles.css, app.js, data.js, vendored Chart.js, fonts
```

---

## Limits and honesty

- **One labelled failure, one unlabelled dam.** Brumadinho is a case study, not a population validation. Sul Superior has no ground-truth outcome in this window and is not a clean negative control.
- **No real event rows in training.** Brumadinho and Sul Superior are never used to fit or calibrate the model or choose thresholds. Threshold selection sees only synthetic worlds.
- **Physics is kinematic, not stability analysis.** The model uses line-of-sight surface motion and rainfall. It does not model pore pressure, dam geometry, material strength or static liquefaction.
- **Scores are synthetic-calibrated.** They reflect synthetic prevalence, not the real base rate of tailings-dam failure. Use them as a triage score, not a field probability.
- **Causality is harder than retrospective analysis.** Hand-picked final phases look cleaner than any real-time replay. Our causal, one-pass alert misses many slow synthetic failures; that is visible in the benchmark.
- **No published coordinates.** Public data carry no map coordinates; all layouts are schematic and illustrative.
- **Respect and responsibility.** Brumadinho killed 270 people. This project is dedicated to them and to the argument that more open, more cautious use of existing satellite evidence is worthwhile. It must not be used for real evacuation decisions without geotechnical engineers, ground instrumentation and emergency plans.

---

## Data and credits

- **Data:** Grebby, S., Sowter, A., Gluyas, J., Toll, D., Gee, D., Athab, A., & Girindran, R. (2020). *Additional Data for “Advanced analysis of satellite data reveals ground deformation precursors to the Brumadinho Tailings Dam collapse”.* Mendeley Data, V1. DOI [10.17632/pf9x7375vd.1](https://doi.org/10.17632/pf9x7375vd.1). Licence **CC BY 4.0**. Hashes in `data/raw/manifest.json`; details in `data/README.md`.
- **Paper:** Grebby et al. (2021), *Communications Earth & Environment* 2, 2. DOI [10.1038/s43247-020-00079-2](https://doi.org/10.1038/s43247-020-00079-2).
- **Methods:** Fukuzono (1985); Voight (1988); Carlà et al. (2017); the published Brumadinho inverse-velocity analysis.
- **Code:** MIT (`LICENSE`). Chart.js is vendored under MIT (`site/vendor/Chart.js-LICENSE.md`); Lucide icons are embedded as an inline sprite under the ISC licence (`site/vendor/LUCIDE-LICENSE.txt`). IBM Plex Sans and IBM Plex Mono are self-hosted under the SIL Open Font License (`site/fonts/OFL-*.txt`).
- **Event:** Built for the Global Innovation League **Computational Science Challenge 2026**.

See `docs/RESULTS.md` for the auto-generated results of the latest build.
