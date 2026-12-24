# Method

## 1. Data and sign convention

- **Inputs:** the five Mendeley Data workbooks (CC BY 4.0). Each InSAR sheet is one monitoring point. Only columns headed `Pixel …` are read; values are converted from metres to millimetres.
- **Motion toward failure:** `motion = −mean(pixel LOS displacement)`. Negative line-of-sight change (away from the satellite) is the direction in which Dam I failed. This is a modelling convention, not a universal rule. Sul Superior is shown under the same convention; its point W moves the other way, which is why W's low risk is not evidence of stability.
- **Per pass:** centre (`motion` = mean of pixels), `pix_sd` (pixel spread), `n_pix`, `pix_se = pix_sd / sqrt(n_pix)`, and `pix_agree` = fraction of pixels whose change over the last three intervals has the same sign as the centre's change.
- **Rainfall:** daily totals become 14-, 30- and 60-day antecedent sums ending on the pass date; `wet_season` is November–March. Rola Moça serves Brumadinho; Cercadinho serves Sul Superior.
- **Causality:** at pass *i*, every feature and every displayed state uses passes ≤ *i* only. The test `test_features_are_causal_under_future_mutation` edits future rows and checks that earlier features and forecasts do not change. Replay states are assembled by taking, for each union date, only passes dated ≤ that date.

## 2. Causal features (26)

| Group | Features |
|---|---|
| Smoothed motion | `vel_short` (derivative at the current pass of a quadratic fit over the last 7 passes), `accel` (its second derivative), `vel_long` (linear slope over the last 10 passes), `vel_delta`, `vel_ratio` |
| Multi-window rates | `rate_recent` (secant over the last ≥ 75 days), `rate_change` (vs the preceding ≥ 75-day window) |
| Inverse velocity | For three velocity series — local quadratic, 4-pass linear slope, 6-pass linear slope — a regression of 1/v on time over the last ≤ 5 positive smoothed velocities within 100 days: slope, R², time-to-zero crossing, number of points (`iv_*`, `iv4_*`, `iv6_*`) |
| Quality & geometry | `pix_agree`, `pix_se`, `drift_snr` |
| Rainfall | `rain_14`, `rain_30`, `rain_60`, `wet_season` |

A row is **usable** when it has at least 4 passes in the last 120 days, a maximum gap ≤ 45 days in that window, and `pix_se ≤ 3 mm`. Otherwise the level is **No call**. Early rows with fewer than 8 prior passes are excluded from synthetic training so that “how much history exists” cannot act as a proxy label.

### Kinematic timing forecast

For each of the three inverse-velocity fits, with positive smoothed velocities `v` at times `t`:

```
z = 1/v,   z = b1 * (t - t_now) + b0
t_f - t_now = -b0 / b1        (only when b1 < 0)
```

A 90% regression interval is calculated from the regression residual variance and the t-distribution critical value (1–2 degrees of freedom). For display, the fit with the highest R² among fits with n ≥ 4, R² ≥ 0.35 and time-to-zero between −30 and +180 days is selected. If none qualifies, the timing box says so. Timing is not used to set the score.

## 3. Synthetic worlds

The model is fitted only to physics-based synthetic worlds; real event rows are never used. Each world is a synthetic monitoring point with 12-day passes, ±1-day jitter, 4% missing passes, cross-pixel noise, common AR(1) noise (σ 0.25–1.1 mm), 4% outliers, and real pooled rainfall features sampled from the two stations.

**Failure worlds (17 passes ending 2–10 days before failure):**
- Secondary creep at rate `v0 ~ 10^U(log10 0.003, log10 0.05)` mm/day, then tertiary creep of duration `L ~ U(30, 150)` days.
- In tertiary creep, velocity follows `v(t) = 1 / (a (t_f − t))`, so 1/v falls linearly to zero at `t_f` (Voight 1988; Fukuzono 1985); `v0` is rescaled if the end speed would exceed 0.65 mm/day.
- Optional seasonal term (35% of worlds, 0.3–1.0 mm).
- A row is a positive (`y = 1`) when failure is within 90 days **and** tertiary creep has begun. Rows before tertiary onset are not labelled as predictable positives.

**Benign worlds (22–28 passes):** consolidation (22%, A 2–25 mm, τ 50–400 d), steady creep (18%, 0–0.14 mm/day), seasonal + storm transients (26%, up to two 1.5–5 mm pulses that rise in 3–7 days and decay in 15–45 days), decelerating logarithmic creep (16%), and displacement steps / near-stationary ground (18%). Optional seasonal term in 40%.

These amplitudes deliberately include hard lookalikes. The benchmark therefore measures how often the detector stays quiet as well as how often it fires.

**Splits (scenario-level, disjoint seeds):** train 800 failure + 600 benign; calibration 300 + 250; test 300 + 250. Generated rows after usability and ≥ 8 prior passes: 16,317 train / 6,495 calibration / 6,572 test. Positive rate ≈ 27–29%.

## 4. Model and calibration

- **Ensemble:** five `HistGradientBoostingClassifier` members (350 iterations, learning rate 0.045, 31 leaves, minimum 25 samples per leaf, L2 = 1.0). Each member is fitted on a random 80% of training scenarios (without replacement), with positive class weight 1.8.
- **Calibration:** each member is Platt-calibrated (logistic regression on the logit of the raw score) on the full synthetic calibration split. Platt is used because it preserves the ordering and top-end resolution that isotonic regression flattened on sparse extreme bins.
- **Output:** median of the five calibrated probabilities; 10th–90th percentile across members is the uncertainty band. This is a “90-day risk score” on the synthetic prevalence, not a real-world failure probability.
- **Thresholds (selected only on cal):**
  - Fix inverse-velocity gate: n ≥ 4, slope < 0, R² ≥ 0.60, zero-crossing in 0–90 days, for any of the three smoothings.
  - **Warning:** smallest score threshold (0.01 grid) such that ≤ 8% of benign calibration worlds produce two consecutive gated passes at/above it.
  - **Critical:** smallest threshold at least 0.08 above Warning such that ≤ 2% of benign calibration worlds produce two consecutive gated Critical passes.
  - **Watch:** Warning − 0.05 (floored at 0.20); score-only, a prompt to look.
  - Result on the current build: **Watch 0.46 · Warning 0.51 · Critical 0.59**.
- **Confirmation:** two consecutive usable passes at Warning or Critical confirm a warning. Lead time is measured from the second pass to 25 January 2019.

## 5. Evaluation

- **Row-level (test worlds):** AUROC, average precision (AP), Brier score, and expected calibration error (ECE) over 10 equal-count bins. Baselines: (a) learning-free inverse-velocity heuristic `max(R² × urgency)` with zero-crossing ≤ 120 d; (b) L2 logistic regression on the same features with balanced classes and Platt calibration.
- **Event-level (test worlds):** any pass and confirmed (two consecutive) passes at Warning or higher; false-warning rates across benign worlds; median lead time on confirmed failure worlds. Critical-only rates are reported in `artifacts/benchmark.json`.
- **Model behaviour:** permutation importance (drop in average precision) of one raw ensemble member on the test worlds, recomputed each build.
- **Real data:** the frozen pipeline is applied to Brumadinho and Sul Superior with no refitting. Brumadinho's event date is used only to compute lead days. Sul Superior has no labels and is reported qualitatively.
- **Why causal real-time results differ from the paper:** Grebby et al. (2021) performed a retrospective inverse-velocity analysis on hand-selected final movement phases of four accelerating points, using centred smoothing and a high-R² subset. Our replay must choose windows at every pass and cannot see the next pass, so it is harder.

## References

- Fukuzono, T. (1985). A new method for predicting the failure time of a slope. *Proc. 4th Int. Conf. and Field Workshop on Landslides*, 145–150.
- Voight, B. (1988). A relation to describe rate-dependent material failure. *Science* 243, 200–203.
- Carlà, T., et al. (2017). Integration of ground-based radar and satellite InSAR data for the analysis of an unexpected slope failure in an open-pit mine. *Engineering Geology*.
- Grebby, S., et al. (2021). Advanced analysis of satellite data reveals ground deformation precursors to the Brumadinho Tailings Dam collapse. *Communications Earth & Environment* 2, 2.
