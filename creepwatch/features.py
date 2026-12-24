"""Causal, physics-informed features for one monitoring point.

Every feature at pass i uses observations up to and including pass i only.
Motion is positive in the failure-relevant direction (see data.SITES).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

SHORT_PASSES = 7        # passes (~84 days at 12-day cadence)
LONG_PASSES = 10        # passes (~126 days)
IV_WINDOW = 100         # days of smoothed velocity used by the inverse-velocity fit
IV_MIN_VELOCITY = 0.01  # mm/day; inverse velocity is not informative below this
MIN_OBS = 4

FEATURES = [
    "vel_short", "accel", "vel_long", "vel_delta", "vel_ratio",
    "iv_slope", "iv_r2", "iv_tf_days", "iv_n",
    "iv4_slope", "iv4_r2", "iv4_tf_days", "iv4_n",
    "iv6_slope", "iv6_r2", "iv6_tf_days", "iv6_n",
    "rate_recent", "rate_change",
    "pix_agree", "pix_se", "drift_snr",
    "rain_14", "rain_30", "rain_60", "wet_season",
]


def _slope_window(t: np.ndarray, y: np.ndarray, i: int, width: int) -> float:
    start = max(0, i - width + 1)
    if i - start + 1 < 3:
        return np.nan
    x = t[start:i + 1] - t[i]
    xc = x - x.mean()
    denom = float(np.dot(xc, xc))
    return float(np.dot(xc, y[start:i + 1] - y[start:i + 1].mean()) / denom) if denom > 0 else np.nan


def _iv_fit(t: np.ndarray, vel: np.ndarray, i: int) -> tuple[float, float, float, int, float, float]:
    """Fit 1/v against time over recent positive smoothed velocities (zero crossing = failure).

    Returns slope, R-squared, time-to-zero, n points, and a 90% regression interval for time-to-zero.
    """
    nan6 = (np.nan, np.nan, np.nan, 0, np.nan, np.nan)
    start = int(np.searchsorted(t, t[i] - IV_WINDOW, side="left"))
    cand = [j for j in range(start, i + 1) if np.isfinite(vel[j]) and vel[j] > IV_MIN_VELOCITY][-5:]
    if len(cand) < 3:
        return (nan6[0], nan6[1], nan6[2], len(cand), nan6[4], nan6[5])
    x = t[cand] - t[i]
    z = 1.0 / vel[cand]
    xx = x - x.mean()
    sxx = float(np.dot(xx, xx))
    if sxx <= 0:
        return (nan6[0], nan6[1], nan6[2], len(cand), nan6[4], nan6[5])
    b1 = float(np.dot(xx, z - z.mean()) / sxx)
    b0 = float(z.mean() - b1 * x.mean())
    fitted = b0 + b1 * x
    sst = float(np.sum((z - z.mean()) ** 2))
    r2 = 1.0 - float(np.sum((z - fitted) ** 2)) / sst if sst > 0 else 0.0
    tf = lo = hi = np.nan
    if b1 < 0:
        tf = float(np.clip(-b0 / b1, -60.0, 400.0))
        df = len(cand) - 2
        tcrit = {1: 6.314, 2: 2.920, 3: 2.353, 4: 2.132}.get(df, 2.0)
        s = float(np.sqrt(np.sum((z - fitted) ** 2) / df))
        se_x0 = (s / abs(b1)) * float(np.sqrt(1.0 / len(cand) + (z.mean() ** 2) / sxx))
        lo = float(np.clip(tf - tcrit * se_x0, -60.0, 400.0))
        hi = float(np.clip(tf + tcrit * se_x0, -60.0, 400.0))
    return b1, float(np.clip(r2, 0.0, 1.0)), tf, len(cand), lo, hi


def _local_derivative(t: np.ndarray, y: np.ndarray, i: int, width: int) -> tuple[float, float]:
    """Value and derivative at t[i] from a causal local polynomial fit on the last `width` passes."""
    start = max(0, i - width + 1)
    x = t[start:i + 1] - t[i]
    yy = y[start:i + 1]
    if len(x) < MIN_OBS or (x[-1] - x[0]) < 30:
        return np.nan, np.nan
    if len(x) >= 5 and (x[-1] - x[0]) >= 45:
        # Quadratic via 3x3 normal equations (faster than polyfit inside the scenario loop).
        A = np.column_stack((x * x, x, np.ones_like(x)))
        coef = np.linalg.lstsq(A, yy, rcond=None)[0]
        return float(coef[1]), float(2.0 * coef[0])
    xm = x.mean()
    denom = float(np.dot(x - xm, x - xm))
    return (float(np.dot(x - xm, yy - yy.mean()) / denom) if denom > 0 else np.nan), 0.0


def kinematics(passes: pd.DataFrame) -> pd.DataFrame:
    """Add velocity, acceleration, inverse-velocity and data-quality columns."""
    df = passes.sort_values("date").reset_index(drop=True).copy()
    n = len(df)
    t = (df["date"] - df["date"].iloc[0]).dt.days.to_numpy(dtype=float)
    m = df["motion"].to_numpy(dtype=float)

    vel = np.full(n, np.nan)
    acc = np.full(n, np.nan)
    vel_long = np.full(n, np.nan)
    for i in range(n):
        vel[i], acc[i] = _local_derivative(t, m, i, SHORT_PASSES)
        start = max(0, i - LONG_PASSES + 1)
        xx = t[start:i + 1] - t[i]
        if len(xx) >= MIN_OBS and (xx[-1] - xx[0]) >= 50:
            xc = xx - xx.mean()
            denom = float(np.dot(xc, xc))
            if denom > 0:
                vel_long[i] = float(np.dot(xc, m[start:i + 1] - m[start:i + 1].mean()) / denom)

    # Inverse-velocity fits on three smoothed-velocity definitions:
    # local quadratic (vel), and trailing linear slopes over 4 and 6 passes.
    vel4 = np.array([_slope_window(t, m, i, 4) for i in range(n)])
    vel6 = np.array([_slope_window(t, m, i, 6) for i in range(n)])
    fits = [
        ("iv_", [_iv_fit(t, vel, i) for i in range(n)]),
        ("iv4_", [_iv_fit(t, vel4, i) for i in range(n)]),
        ("iv6_", [_iv_fit(t, vel6, i) for i in range(n)]),
    ]
    for prefix, vals in fits:
        arr = np.array(vals, dtype=float)
        df[f"{prefix}slope"] = arr[:, 0]
        df[f"{prefix}r2"] = arr[:, 1]
        df[f"{prefix}tf_days"] = arr[:, 2]
        df[f"{prefix}n"] = arr[:, 3].astype(int)
        df[f"{prefix}tf_lo"] = arr[:, 4]
        df[f"{prefix}tf_hi"] = arr[:, 5]

    rate_recent = np.full(n, np.nan)
    rate_change = np.full(n, np.nan)
    for i in range(n):
        j = int(np.searchsorted(t[:i + 1], t[i] - 75, side="right")) - 1
        if j >= 0 and (t[i] - t[j]) >= 45:
            rate_recent[i] = (m[i] - m[j]) / (t[i] - t[j])
            k = int(np.searchsorted(t[:j + 1], t[j] - 75, side="right")) - 1
            if k >= 0 and (t[j] - t[k]) >= 45:
                rate_prev = (m[j] - m[k]) / (t[j] - t[k])
                rate_change[i] = rate_recent[i] - rate_prev

    n_obs120 = np.zeros(n, dtype=int)
    max_gap120 = np.full(n, np.nan)
    for i in range(n):
        start = int(np.searchsorted(t[:i + 1], t[i] - 120, side="left"))
        n_obs120[i] = i - start + 1
        if i - start >= 1:
            max_gap120[i] = float(np.diff(t[start:i + 1]).max())

    df["vel_short"] = vel
    df["accel"] = acc
    df["vel_long"] = vel_long
    df["vel_delta"] = df["vel_short"] - df["vel_long"]
    df["vel_ratio"] = (df["vel_short"] / (df["vel_long"].abs() + 0.01)).clip(-5.0, 25.0)
    df["rate_recent"] = rate_recent
    df["rate_change"] = rate_change
    df["pix_se"] = df["pix_sd"] / np.sqrt(df["n_pix"].clip(lower=1))
    df["drift_snr"] = df["vel_short"] * 12.0 / (df["pix_se"] + 0.1)
    df["n_obs120"] = n_obs120
    df["max_gap120"] = max_gap120
    return df


def usable(df: pd.DataFrame) -> pd.Series:
    """Enough recent, coherent data to make a call (does not use the future)."""
    return (df["n_obs120"] >= MIN_OBS) & (df["max_gap120"].fillna(0) <= 45) & (df["pix_se"] <= 3.0)


def kinematic_gate(df: pd.DataFrame, r2_min: float = 0.60, tf_min: float = 0.0,
                   tf_max: float = 90.0, min_points: int = 4) -> np.ndarray:
    """True where at least one smoothed inverse-velocity fit is credible and near enough."""
    ok = np.zeros(len(df), dtype=bool)
    for pre in ("iv_", "iv4_", "iv6_"):
        ok |= (
            (df[pre + "n"].to_numpy() >= min_points)
            & (df[pre + "slope"].to_numpy() < 0)
            & (df[pre + "r2"].to_numpy() >= r2_min)
            & (df[pre + "tf_days"].to_numpy() >= tf_min)
            & (df[pre + "tf_days"].to_numpy() <= tf_max)
            & df[pre + "r2"].notna().to_numpy()
        )
    return ok
