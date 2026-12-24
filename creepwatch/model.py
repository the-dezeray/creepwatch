"""Physics-informed ML: synthetic training, calibrated ensemble, thresholds, evaluation."""

from __future__ import annotations

from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .build_site import FEATURE_LABELS
from .features import FEATURES, kinematic_gate, kinematics, usable
from .synthetic import features_frame, make_dataset

ROOT = Path(__file__).resolve().parent.parent
ARTIFACTS = ROOT / "artifacts"
CACHE = ARTIFACTS / "cache"
MODEL_PATH = ARTIFACTS / "model.joblib"
SYNTH_CACHE = CACHE / "synthetic_worlds.joblib"

# Each tuple: (role, n_failure_scenarios, n_benign_scenarios, seed)
SPLITS = [
    ("train", 800, 600, 101),
    ("cal", 300, 250, 202),
    ("test", 300, 250, 303),
]
N_MEMBERS = 5
MEMBER_FRACTION = 0.8
W_POS = 1.8
CAL_KIND = "platt"

# Frozen kinematic gate. Every threshold is selected on synthetic calibration data only.
KIN = {"r2_min": 0.60, "tf_min": 0, "tf_max": 90, "min_points": 4}
QUIET_BUDGET_WARNING = 0.08   # confirmed false warnings per point-record
QUIET_BUDGET_CRITICAL = 0.02
WATCH_OFFSET = 0.05
REFERENCE_FEATURES = ["vel_short", "vel_delta", "pix_agree", "drift_snr", "rain_30"]
RANK = {"no_call": -1, "normal": 0, "watch": 1, "warning": 2, "critical": 3}


def logit(p):
    p = np.clip(np.asarray(p, dtype=float), 1e-5, 1 - 1e-5)
    return np.log(p / (1 - p))


def load_or_make_synthetic(force: bool = False, verbose: bool = True) -> dict[str, pd.DataFrame]:
    """Physics-based worlds. Cached after first generation because simulation is the slow part."""
    if SYNTH_CACHE.exists() and not force:
        parts = joblib.load(SYNTH_CACHE)
    else:
        CACHE.mkdir(parents=True, exist_ok=True)
        parts = []
        for role, n_fail, n_benign, seed in SPLITS:
            if verbose:
                print(f"  simulating {role}: {n_fail} failure + {n_benign} benign worlds ...", flush=True)
            parts.append(make_dataset(n_fail, n_benign, seed=seed))
        joblib.dump(parts, SYNTH_CACHE)
    return {split[0]: df for split, df in zip(SPLITS, parts)}


def kin_valid(df: pd.DataFrame) -> np.ndarray:
    """A credible inverse-velocity fit: slope < 0, R^2 >= 0.60, >= 4 points, zero-crossing in 0..90 d."""
    return kinematic_gate(df, KIN["r2_min"], KIN["tf_min"], KIN["tf_max"], KIN["min_points"])


def _apply_calibrator(cal, raw):
    return cal.predict_proba(logit(raw).reshape(-1, 1))[:, 1]


def train_ensemble(train: pd.DataFrame, cal: pd.DataFrame, verbose: bool = True) -> dict:
    """Fit a five-member gradient-boosted ensemble; each member is Platt-calibrated on held-out worlds."""
    Xtrain, ytrain = features_frame(train), train["y"].to_numpy()
    Xcal, ycal = features_frame(cal), cal["y"].to_numpy()
    scenarios = train["scenario"].unique()
    rng = np.random.default_rng(2026)
    members = []
    for k in range(N_MEMBERS):
        pick = rng.choice(scenarios, size=max(1, int(MEMBER_FRACTION * len(scenarios))), replace=False)
        sub = train[train["scenario"].isin(pick)]
        ys = sub["y"].to_numpy()
        model = HistGradientBoostingClassifier(
            max_iter=350, learning_rate=0.045, max_leaf_nodes=31, min_samples_leaf=25,
            l2_regularization=1.0, random_state=100 + k, early_stopping=False,
        )
        model.fit(features_frame(sub), ys, sample_weight=np.where(ys == 1, W_POS, 1.0))
        raw_cal = model.predict_proba(Xcal)[:, 1]
        calibrator = LogisticRegression(C=1e6, max_iter=1000).fit(logit(raw_cal).reshape(-1, 1), ycal)
        members.append({"model": model, "calibrator": calibrator})
        if verbose:
            print(f"  member {k + 1}/{N_MEMBERS} fitted", flush=True)
    return {"members": members, "features": FEATURES, "calibration": CAL_KIND}


def predict_ensemble(artifact: dict, X: pd.DataFrame) -> pd.DataFrame:
    """Median calibrated probability and 10-90% spread across ensemble members."""
    if len(X) == 0:
        return pd.DataFrame({"p": [], "p_lo": [], "p_hi": []})
    preds = []
    for member in artifact["members"]:
        raw = member["model"].predict_proba(X[artifact["features"]])[:, 1]
        preds.append(_apply_calibrator(member["calibrator"], raw))
    arr = np.vstack(preds)
    return pd.DataFrame({
        "p": np.median(arr, axis=0),
        "p_lo": np.quantile(arr, 0.1, axis=0),
        "p_hi": np.quantile(arr, 0.9, axis=0),
    }, index=X.index)


def assign_levels(p, kin_ok, thresholds: dict) -> np.ndarray:
    """normal < watch (score only) < warning (score + kinematic gate) < critical (higher score + gate)."""
    p = np.asarray(p, dtype=float)
    levels = np.full(len(p), "normal", dtype=object)
    levels[p >= thresholds["watch"]] = "watch"
    gated = kin_ok.astype(bool)
    levels[(p >= thresholds["warning"]) & gated] = "warning"
    levels[(p >= thresholds["critical"]) & gated] = "critical"
    return levels


def _hit_rates(df: pd.DataFrame, hit: np.ndarray) -> dict:
    """Scenario-level any / two-consecutive-pass rates and lead time for failure worlds."""
    out = {}
    tmp = pd.DataFrame({"scenario": df["scenario"].to_numpy(), "kind": df["kind"].to_numpy(), "hit": hit.astype(bool)})
    if "days_to_event" in df.columns:
        tmp["days_to_event"] = df["days_to_event"].to_numpy()
    for kind in ("benign", "failure"):
        sub = tmp[tmp["kind"] == kind]
        n = sub["scenario"].nunique()
        any_hits = sustained = 0
        leads = []
        for _, g in sub.groupby("scenario", sort=False):
            h = g["hit"].to_numpy()
            if h.any():
                any_hits += 1
            two = h[:-1] & h[1:]
            if two.any():
                sustained += 1
                if kind == "failure":
                    j = int(np.argmax(two)) + 1
                    leads.append(float(g["days_to_event"].to_numpy()[j]))
        out[f"{kind}_any"] = any_hits / n if n else 0.0
        out[f"{kind}_sustained"] = sustained / n if n else 0.0
        out[f"{kind}_lead_median"] = float(np.median(leads)) if leads else None
    return out


def select_thresholds(cal: pd.DataFrame, p: np.ndarray, verbose: bool = True) -> tuple[dict, dict]:
    """Pick score thresholds on synthetic calibration worlds for a stated false-warning budget."""
    kin_ok = kin_valid(cal)
    grid = np.round(np.arange(0.15, 0.96, 0.01), 2)
    rows = [(float(t), _hit_rates(cal, (p >= t) & kin_ok)) for t in grid]
    ok_warn = [(t, r) for t, r in rows if r["benign_sustained"] <= QUIET_BUDGET_WARNING]
    warn_t, _ = ok_warn[0] if ok_warn else (float(grid[-1]), None)
    crit_rows = []
    for t in grid:
        if t < warn_t + 0.08:
            continue
        r = _hit_rates(cal, (p >= t) & kin_ok)
        if r["benign_sustained"] <= QUIET_BUDGET_CRITICAL:
            crit_rows.append((float(t), r))
    crit_t = crit_rows[0][0] if crit_rows else float(min(0.95, warn_t + 0.15))
    watch_t = float(round(max(0.20, warn_t - WATCH_OFFSET), 2))
    if watch_t >= warn_t:
        watch_t = float(round(max(0.15, warn_t - 0.01), 2))
    thresholds = {
        "watch": watch_t, "warning": warn_t, "critical": crit_t,
        **KIN,
        "confirm_passes": 2,
        "quiet_budget_warning": QUIET_BUDGET_WARNING,
        "quiet_budget_critical": QUIET_BUDGET_CRITICAL,
        "horizon_days": 90,
    }
    cal_events = event_summary(cal, assign_levels(p, kin_ok, thresholds))
    if verbose:
        print(f"  thresholds: watch={watch_t:.2f}  warning={warn_t:.2f}  critical={crit_t:.2f}", flush=True)
    return thresholds, cal_events


def event_summary(df: pd.DataFrame, levels: np.ndarray) -> dict:
    """Warning-or-higher and critical-only event rates for a synthetic split."""
    rank = np.array([RANK.get(x, -1) for x in levels])
    warn = _hit_rates(df, rank >= RANK["warning"])
    crit = _hit_rates(df, rank >= RANK["critical"])
    return {
        "failure_sustained_recall": warn["failure_sustained"],
        "failure_any_recall": warn["failure_any"],
        "benign_sustained_rate": warn["benign_sustained"],
        "benign_any_rate": warn["benign_any"],
        "median_lead_days": None if warn["failure_lead_median"] is None else int(round(warn["failure_lead_median"])),
        "critical_sustained_recall": crit["failure_sustained"],
        "critical_any_recall": crit["failure_any"],
        "benign_critical_sustained_rate": crit["benign_sustained"],
    }


def quantile_calibration(y, p, n_bins: int = 10) -> tuple[list[float], list[float], list[int], float]:
    """Reliability curve and expected calibration error with equal-count bins."""
    y = np.asarray(y, dtype=float)
    p = np.asarray(p, dtype=float)
    order = np.argsort(p, kind="mergesort")
    pred, obs, count = [], [], []
    ece = 0.0
    for idx in np.array_split(order, n_bins):
        if len(idx) == 0:
            continue
        mp, mo = float(p[idx].mean()), float(y[idx].mean())
        pred.append(mp); obs.append(mo); count.append(int(len(idx)))
        ece += len(idx) / len(y) * abs(mo - mp)
    return pred, obs, count, float(ece)


def _metrics(y, p) -> dict:
    return {
        "auroc": float(roc_auc_score(y, p)),
        "ap": float(average_precision_score(y, p)),
        "brier": float(brier_score_loss(y, p)),
    }


def physics_score(df: pd.DataFrame) -> np.ndarray:
    """Best inverse-velocity evidence without learning: R^2 x urgency (zero-crossing within 120 d)."""
    scores = np.zeros(len(df), dtype=float)
    for pre in ("iv_", "iv4_", "iv6_"):
        valid = (
            (df[pre + "n"].to_numpy() >= 4) & (df[pre + "slope"].to_numpy() < 0)
            & (df[pre + "tf_days"].to_numpy() >= 0) & (df[pre + "tf_days"].to_numpy() <= 120)
            & df[pre + "r2"].notna().to_numpy()
        )
        urgency = np.clip(1.0 - df[pre + "tf_days"].to_numpy(dtype=float) / 120.0, 0.0, 1.0)
        s = np.where(valid, df[pre + "r2"].to_numpy(dtype=float) * urgency, 0.0)
        scores = np.maximum(scores, np.nan_to_num(s))
    return scores


def fit_logistic(train: pd.DataFrame, cal: pd.DataFrame) -> tuple[object, LogisticRegression]:
    Xtr, ytr = features_frame(train), train["y"].to_numpy()
    Xcal, ycal = features_frame(cal), cal["y"].to_numpy()
    pipe = make_pipeline(
        SimpleImputer(strategy="median"), StandardScaler(),
        LogisticRegression(C=1.0, max_iter=3000, class_weight="balanced"),
    ).fit(Xtr, ytr)
    raw = pipe.predict_proba(Xcal)[:, 1]
    calib = LogisticRegression(C=1e6, max_iter=1000).fit(logit(raw).reshape(-1, 1), ycal)
    return pipe, calib


def reference_quantiles(train: pd.DataFrame) -> dict:
    """Benign-reference quantiles used only for the human-readable evidence bars in the UI."""
    ben = train[train["kind"] == "benign"]
    ref = {}
    for f in REFERENCE_FEATURES:
        vals = ben[f].dropna().to_numpy(dtype=float)
        ref[f + "_q50"] = float(np.quantile(vals, 0.50))
        ref[f + "_q95"] = float(np.quantile(vals, 0.95))
    return ref


def train_and_evaluate(train: pd.DataFrame, cal: pd.DataFrame, test: pd.DataFrame, verbose: bool = True) -> tuple[dict, dict]:
    """Train the final ensemble on synthetic worlds and return (artifact, benchmark)."""
    artifact = train_ensemble(train, cal, verbose=verbose)
    p_cal = predict_ensemble(artifact, features_frame(cal))["p"].to_numpy()
    thresholds, cal_events = select_thresholds(cal, p_cal, verbose=verbose)
    artifact["thresholds"] = thresholds
    artifact["reference"] = reference_quantiles(train)

    Xte, yte = features_frame(test), test["y"].to_numpy()
    pred = predict_ensemble(artifact, Xte)
    p = pred["p"].to_numpy()
    levels = assign_levels(p, kin_valid(test), thresholds)
    test_events = event_summary(test, levels)
    curve_pred, curve_obs, curve_count, curve_ece = quantile_calibration(yte, p)
    model_metrics = _metrics(yte, p)
    model_metrics["ece"] = curve_ece

    # Baselines
    phys = physics_score(test)
    physics_metrics = {"auroc": float(roc_auc_score(yte, phys)), "ap": float(average_precision_score(yte, phys)), "brier": None, "ece": None}
    pipe, lg_cal = fit_logistic(train, cal)
    lg_test = _apply_calibrator(lg_cal, pipe.predict_proba(Xte)[:, 1])
    logistic_metrics = _metrics(yte, lg_test)
    logistic_metrics["ece"] = quantile_calibration(yte, lg_test)[3]

    # Model behaviour: permutation importance of one raw member on the test worlds.
    importance = []
    if verbose:
        print("  computing permutation importance ...", flush=True)
    pi = permutation_importance(
        artifact["members"][0]["model"], Xte, yte, scoring="average_precision",
        n_repeats=3, random_state=7, n_jobs=1,
    )
    for i, feat in enumerate(FEATURES):
        importance.append({"feature": feat, "label": FEATURE_LABELS.get(feat, feat), "drop": float(max(0.0, pi.importances_mean[i]))})
    importance.sort(key=lambda x: x["drop"], reverse=True)

    benchmark = {
        "test": {
            "n_rows": int(len(test)),
            "n_fail_scenarios": int(test.loc[test["kind"] == "failure", "scenario"].nunique()),
            "n_benign_scenarios": int(test.loc[test["kind"] == "benign", "scenario"].nunique()),
            "prevalence": float(yte.mean()),
        },
        "calibration": {"pred": curve_pred, "observed": curve_obs, "count": curve_count},
        "metrics": {"model": model_metrics, "logistic": logistic_metrics, "physics": physics_metrics},
        "events": test_events,
        "cal_events": cal_events,
        "thresholds": thresholds,
        "importance": importance,
        "reference": artifact["reference"],
    }
    return artifact, benchmark


def score_site_pass_frame(artifact: dict, raw: pd.DataFrame) -> pd.DataFrame:
    """Apply the frozen model to one monitoring point's raw passes (causal features are built first)."""
    feat = kinematics(raw)
    ok = usable(feat).to_numpy()
    feat["usable"] = ok
    for col in ("p", "p_lo", "p_hi"):
        feat[col] = np.nan
    if ok.any():
        pred = predict_ensemble(artifact, features_frame(feat.loc[ok]))
        feat.loc[ok, ["p", "p_lo", "p_hi"]] = pred[["p", "p_lo", "p_hi"]].to_numpy()
    return feat
