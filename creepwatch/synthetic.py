"""Physics-based synthetic scenarios for training and calibration.

Failure precursors follow tertiary creep: inverse velocity falls linearly to zero
at the failure time (Voight, 1988; Fukuzono, 1985). Benign lookalikes cover
consolidation, steady creep, seasonal/storm transients, decelerating creep and
measurement steps. The real Brumadinho and Sul Superior records are never used
to fit the model.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .data import HORIZON_DAYS, RAW, rain_pool
from .features import FEATURES, kinematics, usable

BASE_DATE = pd.Timestamp("2018-01-01")


def _pass_grid(n: int, rng: np.random.Generator) -> np.ndarray:
    """n passes ending at t=0, ~12-day cadence, small timing jitter and 4% missing."""
    base = -12.0 * np.arange(n - 1, -1, -1)
    t = base + rng.integers(-1, 2, size=n) - 0.0
    t[-1] = 0.0
    keep = rng.random(n) > 0.04
    keep[-1] = True
    return np.sort(t[keep])


def _observe(m_true: np.ndarray, t: np.ndarray, rng: np.random.Generator) -> pd.DataFrame:
    """Turn true motion into noisy InSAR-like passes with pixel-quality summaries."""
    n = len(t)
    sigma_pix = rng.uniform(1.5, 7.5)
    n_pix = int(rng.choice([25, 32, 40, 50, 70, 100, 150, 208]))
    k = 9
    pixel_series = m_true[:, None] + rng.normal(0.0, sigma_pix, size=(n, k))
    pix_sd = pixel_series.std(axis=1, ddof=1)

    sigma_c = rng.uniform(0.25, 1.1)
    rho = rng.uniform(0.05, 0.55)
    common = np.zeros(n)
    common[0] = rng.normal(0.0, sigma_c)
    for i in range(1, n):
        common[i] = rho * common[i - 1] + np.sqrt(1.0 - rho ** 2) * sigma_c * rng.normal()
    m_obs = m_true + common + rng.normal(0.0, 0.12, size=n)
    spikes = rng.random(n) < 0.04
    if spikes.any():
        m_obs[spikes] += rng.choice([-1.0, 1.0], size=int(spikes.sum())) * rng.uniform(1.5, 4.0, size=int(spikes.sum()))

    agree = np.full(n, np.nan)
    for i in range(3, n):
        dc = m_obs[i] - m_obs[i - 3]
        if abs(dc) < 1e-9:
            agree[i] = 0.5
        else:
            dp = pixel_series[i] - pixel_series[i - 3]
            agree[i] = float(np.mean(np.sign(dp) == np.sign(dc)))

    dates = BASE_DATE + pd.to_timedelta(np.round(t).astype(int), unit="D")
    return pd.DataFrame({"date": dates, "motion": m_obs, "pix_sd": pix_sd, "n_pix": n_pix, "pix_agree": agree})


def _failure_motion(t: np.ndarray, rng: np.random.Generator) -> tuple[np.ndarray, float, float]:
    """Tertiary creep ending at failure. Last pass sits delta days before failure."""
    delta = rng.uniform(2.0, 10.0)          # days from last pass to failure
    L = rng.uniform(30.0, 150.0)            # duration of tertiary acceleration
    v0 = 10 ** rng.uniform(np.log10(0.003), np.log10(0.05))
    v_end = v0 * L / delta
    if v_end > 0.65:
        v0 *= 0.65 / v_end * rng.uniform(0.8, 1.0)
    tf = delta
    t_on = tf - L
    m = np.where(t <= t_on, v0 * t, v0 * t_on + v0 * L * np.log(L / np.maximum(tf - t, 1e-6)))
    if rng.random() < 0.35:
        amp = rng.uniform(0.3, 1.0)
        m = m + amp * np.sin(2 * np.pi * (t + rng.uniform(0, 365)) / 365.0)
    return m, tf, L


def _benign_motion(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    s = t - t[0]
    span = s[-1]
    family = int(rng.choice(5, p=[0.22, 0.18, 0.26, 0.16, 0.18]))
    seasonal = 0.0
    if rng.random() < 0.4:
        seasonal = rng.uniform(0.3, 1.0) * np.sin(2 * np.pi * (s + rng.uniform(0, 365)) / 365.0)

    if family == 0:  # consolidation: velocity decays
        A = rng.uniform(2.0, 25.0)
        tau = rng.uniform(50.0, 400.0)
        m = A * (1.0 - np.exp(-s / tau)) + rng.uniform(0.0, 0.015) * s
    elif family == 1:  # steady creep
        m = rng.uniform(0.0, 0.14) * s
    elif family == 2:  # seasonal + storm transients (acceleration that recovers)
        m = rng.uniform(0.0, 0.04) * s + rng.uniform(2.0, 9.0) * np.sin(
            2 * np.pi * (s + rng.uniform(0, 365)) / 365.0
        )
        for _ in range(int(rng.integers(1, 3))):
            t0 = rng.uniform(0.12, 0.85) * span
            amp = rng.uniform(1.5, 5.0)
            rise = rng.uniform(3.0, 7.0)
            decay = rng.uniform(15.0, 45.0)
            dt = np.maximum(s - t0, 0.0)
            m = m + np.where(s > t0, amp * (1.0 - np.exp(-dt / rise)) * np.exp(-dt / decay), 0.0)
    elif family == 3:  # decelerating (logarithmic) creep
        c = rng.uniform(0.8, 6.0)
        tau = rng.uniform(20.0, 150.0)
        m = c * np.log1p(s / tau) + rng.uniform(0.0, 0.02) * s
    else:  # measurement steps / near-stationary ground
        m = rng.uniform(0.0, 0.025) * s
        for _ in range(int(rng.integers(0, 3))):
            ts = rng.uniform(0.1, 0.9) * span
            m = m + np.where(s > ts, rng.choice([-1.0, 1.0]) * rng.uniform(1.0, 4.0), 0.0)
    return m + seasonal


def _rain_slice(pool: pd.DataFrame, t: np.ndarray, rng: np.random.Generator) -> pd.DataFrame:
    lo = int(np.ceil(-t[0])) + 2
    j_end = int(rng.integers(lo, len(pool) - 2))
    idx = np.clip(j_end + np.round(t).astype(int), 0, len(pool) - 1)
    return pool.iloc[idx][["rain_14", "rain_30", "rain_60", "wet_season"]].reset_index(drop=True)


def make_dataset(n_fail: int, n_benign: int, seed: int, raw_dir: Path = RAW) -> pd.DataFrame:
    """Generate labelled pass-level rows from fresh synthetic scenarios."""
    rng = np.random.default_rng(seed)
    pools = rain_pool(raw_dir)
    frames = []
    scenario = 0

    for _ in range(n_fail):
        t = _pass_grid(17, rng)
        m_true, tf, L = _failure_motion(t, rng)
        obs = _observe(m_true, t, rng)
        pool = pools[int(rng.integers(0, len(pools)))]
        obs = pd.concat([obs, _rain_slice(pool, t, rng)], axis=1)
        feat = kinematics(obs)
        # Skip the warm-up and all pre-acceleration passes: keeps the task well posed and stops
        # "how much history exists" from acting as a proxy label.
        feat = feat[usable(feat) & (feat.index >= 8)].copy()
        ti = t[feat.index]
        # A positive means: failure is within 90 days AND tertiary creep has begun.
        feat["y"] = ((tf - ti) <= HORIZON_DAYS) & (ti >= tf - L)
        feat["days_to_event"] = tf - ti
        feat["scenario"] = scenario
        feat["kind"] = "failure"
        scenario += 1
        frames.append(feat)

    for _ in range(n_benign):
        n = int(rng.integers(22, 29))
        t = _pass_grid(n, rng)
        m_true = _benign_motion(t, rng)
        obs = _observe(m_true, t, rng)
        pool = pools[int(rng.integers(0, len(pools)))]
        obs = pd.concat([obs, _rain_slice(pool, t, rng)], axis=1)
        feat = kinematics(obs)
        feat = feat[usable(feat) & (feat.index >= 8)].copy()
        feat["y"] = False
        feat["days_to_event"] = np.nan
        feat["scenario"] = scenario
        feat["kind"] = "benign"
        scenario += 1
        frames.append(feat)

    data = pd.concat(frames, ignore_index=True)
    data["y"] = data["y"].astype(int)
    return data


def features_frame(df: pd.DataFrame) -> pd.DataFrame:
    return df[FEATURES].astype(float)
