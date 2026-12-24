"""CreepWatch checks: data integrity, causality, kinematics, policy and built artifacts."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from creepwatch.build_site import choose_forecast, FEATURE_LABELS
from creepwatch.data import SITES, load_site
from creepwatch.features import FEATURES, kinematic_gate, kinematics, usable
from creepwatch.model import MODEL_PATH, _hit_rates, assign_levels, event_summary, kin_valid

ROOT = Path(__file__).resolve().parent.parent
SITE_DATA = ROOT / "site" / "data.js"


def test_dataset_shape_and_conventions():
    br = load_site("brumadinho")
    su = load_site("sul_superior")
    assert br["passes"].shape[0] == 6 * 44
    assert su["passes"].shape[0] == 4 * 58
    assert int(br["passes"]["n_pix"].sum() + su["passes"]["n_pix"].sum()) == 34620
    assert br["event_date"] == "2019-01-25" and su["event_date"] is None
    # Positive motion = toward failure (negative LOS). P3's raw mean moves about -12 mm by Jan 2019.
    p3 = br["passes"].query("id == 'P3'").sort_values("date")
    assert p3["motion"].iloc[-1] == pytest.approx(11.9, abs=0.3)
    assert p3["pix_agree"].iloc[-1] > 0.9
    for col in ("rain_14", "rain_30", "rain_60", "wet_season"):
        assert col in br["passes"].columns and br["passes"][col].notna().all()
    assert (br["passes"]["rain_60"] >= br["passes"]["rain_30"] - 1e-6).all()


def test_features_are_causal_under_future_mutation():
    raw = load_site("brumadinho")["passes"].query("id == 'P3'").sort_values("date").reset_index(drop=True)
    cut = 30
    base = kinematics(raw)
    mutated = raw.copy()
    mutated.loc[cut + 1:, "motion"] = mutated.loc[cut + 1:, "motion"] + 250.0
    alt = kinematics(mutated)
    cols = FEATURES + ["iv_tf_lo", "iv_tf_hi", "iv6_tf_lo", "iv6_tf_hi", "usable"]
    pd.testing.assert_frame_equal(base.loc[:cut, [c for c in cols if c != "usable"]],
                                  alt.loc[:cut, [c for c in cols if c != "usable"]], check_exact=False)
    assert choose_forecast(base.iloc[cut]) == choose_forecast(alt.iloc[cut])


def test_kinematic_gate_matches_definition():
    df = kinematics(load_site("brumadinho")["passes"].query("id == 'P3'"))
    gate = kinematic_gate(df, r2_min=0.6, tf_min=0, tf_max=90, min_points=4)
    any_fit = np.zeros(len(df), dtype=bool)
    for pre in ("iv_", "iv4_", "iv6_"):
        any_fit |= ((df[pre + "n"] >= 4) & (df[pre + "slope"] < 0) & (df[pre + "r2"] >= 0.6)
                    & (df[pre + "tf_days"] >= 0) & (df[pre + "tf_days"] <= 90) & df[pre + "r2"].notna()).to_numpy()
    assert np.array_equal(gate, any_fit)
    assert np.array_equal(kin_valid(df), gate)


def test_inverse_velocity_forecast_recovers_planted_zero_crossing():
    tf, L, v0, delta = 100.0, 60.0, 0.01, 6.0
    t = np.sort(tf - delta - 12.0 * np.arange(9))
    motion = v0 * L * np.log(L / (tf - t))
    df = pd.DataFrame({
        "date": pd.Timestamp("2018-01-01") + pd.to_timedelta(t.astype(int), unit="D"),
        "motion": motion, "pix_sd": 3.0, "n_pix": 40, "pix_agree": 0.9,
    })
    k = kinematics(df)
    forecast = choose_forecast(k.iloc[-1])
    assert forecast is not None
    assert 0 < forecast["tf_days"] < 45
    assert forecast["lo"] <= forecast["tf_days"] <= forecast["hi"]
    assert forecast["r2"] > 0.95 and forecast["n"] >= 4
    assert forecast["method"] in {"6-pass slope", "4-pass slope", "local quadratic"}


def test_alert_policy_gate_and_confirmation():
    thresholds = {"watch": 0.40, "warning": 0.50, "critical": 0.60}
    p = np.array([0.10, 0.45, 0.55, 0.55, 0.70, 0.70])
    gate = np.array([False, False, False, True, False, True])
    lv = assign_levels(p, gate, thresholds)
    assert lv.tolist() == ["normal", "watch", "watch", "warning", "watch", "critical"]

    df = pd.DataFrame({
        "scenario": [0, 0, 0, 1, 1, 1, 2, 2],
        "kind": ["failure", "failure", "failure", "benign", "benign", "benign", "failure", "failure"],
        "days_to_event": [30.0, 20.0, 10.0, np.nan, np.nan, np.nan, 20.0, 10.0],
    })
    levels = np.array(["normal", "warning", "warning", "normal", "critical", "normal", "warning", "normal"])
    ev = event_summary(df, levels)
    assert ev["failure_sustained_recall"] == pytest.approx(0.5)     # one of two failure worlds
    assert ev["failure_any_recall"] == pytest.approx(1.0)
    assert ev["benign_sustained_rate"] == 0.0
    assert ev["benign_any_rate"] == pytest.approx(1.0)
    assert ev["median_lead_days"] == 10


def test_hit_rates_single_pass_and_lead():
    df = pd.DataFrame({
        "scenario": [0, 0, 0, 1, 1, 1],
        "kind": ["failure"] * 3 + ["benign"] * 3,
        "days_to_event": [30.0, 20.0, 10.0, np.nan, np.nan, np.nan],
    })
    r = _hit_rates(df, np.array([False, True, True, True, False, True]))
    assert r["failure_any"] == 1.0 and r["failure_sustained"] == 1.0
    assert r["benign_any"] == 1.0 and r["benign_sustained"] == 0.0
    assert r["failure_lead_median"] == 10.0


def _load_site_payload():
    if not SITE_DATA.exists():
        pytest.skip("run `python -m creepwatch run` first")
    text = SITE_DATA.read_text(encoding="utf-8")
    return json.loads(text[text.index("=") + 1:].rstrip(";\n"))


def test_built_model_and_site_payload_are_consistent():
    payload = _load_site_payload()
    meta = payload["meta"]
    t = meta["thresholds"]
    assert 0 < t["watch"] < t["warning"] < t["critical"] < 1
    assert t["r2_min"] == 0.6 and t["tf_max"] == 90 and t["confirm_passes"] == 2
    assert set(payload["sites"]) == {"brumadinho", "sul_superior"}
    assert payload["sites"]["brumadinho"]["event_date"] == "2019-01-25"
    assert len(payload["sites"]["brumadinho"]["dates"]) > 40

    br = payload["sites"]["brumadinho"]
    # Replay must never show a pass later than the decision date.
    for rec in br["replay"]:
        for st in rec["points"].values():
            if st is not None:
                assert st["date"] <= rec["date"]
    assert br["summary"]["first_confirmed_warning"] is not None
    assert br["summary"]["first_confirmed_warning"]["date"] <= br["event_date"]
    # Closing the loop on the lead table: confirmed warnings must precede the collapse.
    for lid, sm in br["summary"]["locations"].items():
        if sm["lead_days"] is not None:
            assert sm["lead_days"] > 0
        assert sm["peak_p"] is not None

    # Probabilities are bounded and the band brackets the median.
    for loc, rows in br["series"].items():
        for r in rows:
            if r["p"] is not None:
                assert 0 <= r["p_lo"] <= r["p"] + 1e-4 and r["p"] <= r["p_hi"] + 1e-4 <= 1.001
                assert r["level"] in {"normal", "watch", "warning", "critical"}
            else:
                assert r["level"] == "no_call"

    b = payload["benchmark"]
    assert b["metrics"]["model"]["auroc"] > b["metrics"]["logistic"]["auroc"] > b["metrics"]["physics"]["auroc"]
    assert b["metrics"]["model"]["brier"] < 0.25
    assert len(b["calibration"]["pred"]) == len(b["calibration"]["observed"]) == 10
    assert b["test"]["n_rows"] > 5000
    assert len(b["importance"]) == len(FEATURES)
    assert all(x["feature"] in FEATURE_LABELS for x in b["importance"])
    # The UI text should not claim Brumadinho was used for fitting.
    assert meta["training"]["train"]["failure_scenarios"] == 800


def test_saved_model_artifact_loads():
    if not MODEL_PATH.exists():
        pytest.skip("run `python -m creepwatch run` first")
    import joblib

    art = joblib.load(MODEL_PATH)
    assert len(art["members"]) == 5
    assert set(art["features"]) == set(FEATURES)
    assert "thresholds" in art and "reference" in art
