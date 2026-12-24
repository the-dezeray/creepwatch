"""Turn scored sites and benchmark numbers into the static CreepWatch dashboard."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from .features import kinematic_gate

ROOT = Path(__file__).resolve().parent.parent
SITE_DIR = ROOT / "site"

FEATURE_LABELS = {
    "vel_short": "Recent smoothed speed",
    "accel": "Acceleration (curvature)",
    "vel_long": "4-month velocity",
    "vel_delta": "Speed above trend",
    "vel_ratio": "Speed / long-run speed",
    "iv_slope": "1/v slope (local quadratic)",
    "iv_r2": "1/v fit (local quadratic)",
    "iv_tf_days": "1/v time-to-zero (local quadratic)",
    "iv_n": "1/v points (local quadratic)",
    "iv4_slope": "1/v slope (4-pass slope)",
    "iv4_r2": "1/v fit (4-pass slope)",
    "iv4_tf_days": "1/v time-to-zero (4-pass)",
    "iv4_n": "1/v points (4-pass)",
    "iv6_slope": "1/v slope (6-pass slope)",
    "iv6_r2": "1/v fit (6-pass slope)",
    "iv6_tf_days": "1/v time-to-zero (6-pass)",
    "iv6_n": "1/v points (6-pass)",
    "rate_recent": "Recent displacement rate",
    "rate_change": "Rate change vs prior window",
    "pix_agree": "Pixel agreement",
    "pix_se": "Pixel standard error",
    "drift_snr": "Signal-to-noise of drift",
    "rain_14": "Rain, last 14 days",
    "rain_30": "Rain, last 30 days",
    "rain_60": "Rain, last 60 days",
    "wet_season": "Wet season indicator",
}

LEVEL_RANK = {"no_call": -1, "normal": 0, "watch": 1, "warning": 2, "critical": 3}


def _num(v, digits=4):
    """JSON-safe rounded float or None."""
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(f):
        return None
    return round(f, digits)


def _date(v):
    if v is None:
        return None
    return pd.Timestamp(v).strftime("%Y-%m-%d")


def _level(p, kin_ok, thresholds, usable_flag=True):
    """Watch is score-only; Warning/Critical also need a credible inverse-velocity fit."""
    if not usable_flag or p is None or not math.isfinite(float(p)):
        return "no_call"
    if p >= thresholds["warning"] and kin_ok:
        return "critical" if p >= thresholds["critical"] else "warning"
    if p >= thresholds["watch"]:
        return "watch"
    return "normal"


def choose_forecast(row) -> dict | None:
    """Pick the most credible inverse-velocity timing fit for one pass."""
    options = [("iv6_", "6-pass slope"), ("iv4_", "4-pass slope"), ("iv_", "local quadratic")]
    best = None
    for prefix, label in options:
        slope = row.get(prefix + "slope")
        r2 = row.get(prefix + "r2")
        tf = row.get(prefix + "tf_days")
        n = row.get(prefix + "n", 0)
        lo = row.get(prefix + "tf_lo")
        hi = row.get(prefix + "tf_hi")
        if not all(_finite(v) for v in (slope, r2, tf, lo, hi)) or n < 4:
            continue
        if slope >= 0 or r2 < 0.35 or tf < -30 or tf > 180:
            continue
        if best is None or r2 > best["r2"] + 1e-9:
            best = {
                "tf_days": _num(tf, 1),
                "lo": _num(lo, 1),
                "hi": _num(hi, 1),
                "r2": _num(r2, 3),
                "n": int(n),
                "method": label,
            }
    return best


def _finite(v) -> bool:
    try:
        return v is not None and math.isfinite(float(v))
    except (TypeError, ValueError):
        return False


def _norm(val, ref, key, cap=1.0):
    if not _finite(val):
        return 0.0
    q50, q95 = ref[key + "_q50"], ref[key + "_q95"]
    if not _finite(q50) or not _finite(q95) or q95 - q50 < 1e-9:
        return 0.0
    return float(np.clip((float(val) - q50) / (q95 - q50), 0.0, cap))


def drivers_for_pass(row, usable_flag, ref) -> list[dict]:
    """Human-readable evidence bars relative to synthetic benign ground."""
    if not usable_flag:
        return []
    out = []
    vs = row.get("vel_short")
    if _finite(vs):
        s = _norm(vs, ref, "vel_short", 1.0)
        if vs > 0:
            out.append({"label": "Motion rate", "detail": f"{float(vs):+.2f} mm/day toward failure", "strength": s * 0.95})
    vd = row.get("vel_delta")
    if _finite(vd):
        s = _norm(vd, ref, "vel_delta", 1.0)
        out.append({"label": "Acceleration", "detail": f"{float(vd):+.2f} mm/day versus 4-month trend", "strength": s})
    # Best credible inverse-velocity fit for the evidence bar.
    fits = []
    for prefix, label in [("iv6_", "6-pass slope"), ("iv4_", "4-pass slope"), ("iv_", "local quadratic")]:
        sl, r2, tf, n = (row.get(prefix + "slope"), row.get(prefix + "r2"), row.get(prefix + "tf_days"), row.get(prefix + "n", 0))
        if all(_finite(v) for v in (sl, r2, tf)) and n >= 4 and sl < 0 and r2 >= 0.35:
            urgency = float(np.clip((150.0 - float(tf)) / 150.0, 0.2, 1.0))
            fits.append((float(r2) * urgency, float(r2), float(tf), n, label))
    if fits:
        best = max(fits, key=lambda x: x[0])  # (strength, R², tf_days, n, label)
        _, r2, tf, n, label = best
        when = f"{tf:+.0f} d" if tf < 0 else f"{tf:.0f} d"
        out.append({"label": "Inverse velocity", "detail": f"R² {r2:.2f} · zero-crossing {when} · {label}", "strength": best[0]})
    agree = row.get("pix_agree")
    snr = row.get("drift_snr")
    if _finite(agree) and _finite(snr):
        a_s = _norm(agree, ref, "pix_agree", 1.0)
        snr_s = float(np.clip(float(snr) / 4.0, 0.0, 1.0))
        if a_s > 0:
            out.append({"label": "Spatial coherence", "detail": f"{float(agree) * 100:.0f}% of pixels agree · SNR {float(snr):.1f}", "strength": a_s * snr_s})
    rain = row.get("rain_30")
    if _finite(rain):
        s = _norm(rain, ref, "rain_30", 1.0) * 0.65
        out.append({"label": "Rainfall loading", "detail": f"{float(rain):.0f} mm in the last 30 days", "strength": s})
    out = [d for d in out if d["strength"] >= 0.12]
    out.sort(key=lambda d: d["strength"], reverse=True)
    for d in out:
        d["strength"] = _num(d["strength"], 3)
    return out[:4]


def _span_state(df: pd.DataFrame, i: int, p: dict, level: str, ref: dict) -> dict:
    row = df.iloc[i]
    return {
        "date": _date(row["date"]),
        "pass_date": _date(row["date"]),
        "motion": _num(row["motion"], 2),
        "pix_sd": _num(row["pix_sd"], 2),
        "pix_se": _num(row["pix_sd"] / np.sqrt(max(row["n_pix"], 1)), 2),
        "n_pix": int(row["n_pix"]),
        "pix_agree": _num(row["pix_agree"], 3),
        "rain_30": _num(row.get("rain_30"), 1),
        "usable": bool(p["usable"]),
        "p": p["p"], "p_lo": p["p_lo"], "p_hi": p["p_hi"],
        "level": level,
        "forecast": choose_forecast(row) if p["usable"] else None,
        "drivers": drivers_for_pass(row, p["usable"], ref),
    }


def _confirmed(rows: list[dict], rank_min: int, max_gap_days: int = 45) -> dict | None:
    """Second of two consecutive usable passes at or above rank_min."""
    prev = None
    for r in rows:
        if not r["usable"] or LEVEL_RANK[r["level"]] < rank_min:
            prev = None
            continue
        if prev is not None:
            gap = (pd.Timestamp(r["date"]) - pd.Timestamp(prev["date"])).days
            if gap <= max_gap_days:
                return {"date": r["date"], "p": r["p"]}
        prev = r
    return None


def _first(rows: list[dict], rank_min: int) -> dict | None:
    for r in rows:
        if r["usable"] and LEVEL_RANK[r["level"]] >= rank_min:
            return {"date": r["date"], "p": r["p"]}
    return None


def build_site_payload(site_in: dict, score_fn, thresholds: dict, ref: dict) -> dict:
    """Score every point and build the causal replay + summaries for one site."""
    passes = site_in["passes"]
    loc_meta = site_in["locations"]
    event_date = site_in.get("event_date")

    series, loc_summaries, all_dates = {}, {}, set()
    for loc in loc_meta:
        lid = loc["id"]
        raw = passes[passes["id"] == lid].sort_values("date").reset_index(drop=True)
        scored = score_fn(raw)  # DataFrame with p, p_lo, p_hi, usable
        gate = kinematic_gate(scored, thresholds["r2_min"], thresholds["tf_min"], thresholds["tf_max"], thresholds["min_points"])
        rows = []
        for i in range(len(scored)):
            usable_flag = bool(scored["usable"].iat[i]) and _finite(scored["p"].iat[i])
            p = {"p": _num(scored["p"].iat[i], 4) if usable_flag else None,
                 "p_lo": _num(scored["p_lo"].iat[i], 4) if usable_flag else None,
                 "p_hi": _num(scored["p_hi"].iat[i], 4) if usable_flag else None,
                 "usable": usable_flag}
            lv = _level(p["p"], bool(gate[i]), thresholds, usable_flag)
            rows.append(_span_state(scored, i, p, lv, ref))
        series[lid] = rows
        all_dates.update(r["date"] for r in rows)

        usable_rows = [r for r in rows if r["usable"]]
        fw = _first(rows, 1)
        fwn = _first(rows, 2)
        fc = _confirmed(rows, 2)
        fc_crit = _confirmed(rows, 3)
        peak_row = max(usable_rows, key=lambda r: r["p"]) if usable_rows else None
        last = rows[-1]
        summary = {
            "n_passes": len(rows),
            "last_pass": rows[-1]["date"],
            "first_watch": fw,
            "first_warning": fwn,
            "confirmed_warning": fc,
            "confirmed_critical": fc_crit,
            "lead_days": (pd.Timestamp(event_date) - pd.Timestamp(fc["date"])).days if (event_date and fc) else None,
            "first_watch_point": fw and {"date": fw["date"], "point": lid, "p": fw["p"]},
            "first_warning_point": fwn and {"date": fwn["date"], "point": lid, "p": fwn["p"]},
            "confirmed_warning_point": fc and {"date": fc["date"], "point": lid, "p": fc["p"]},
            "peak_p": peak_row["p"] if peak_row else None,
            "peak_date": peak_row["date"] if peak_row else None,
            "peak_level": max((r["level"] for r in usable_rows), key=lambda lv: LEVEL_RANK[lv]) if usable_rows else "no_call",
            "final_p": last["p"], "final_level": last["level"], "final_date": last["date"],
        }
        loc_summaries[lid] = summary

    dates = sorted(all_dates)
    replay = []
    for d in dates:
        points = {}
        best = None
        for loc in loc_meta:
            lid = loc["id"]
            hist = [r for r in series[lid] if r["date"] <= d]
            if not hist:
                points[lid] = None
                continue
            cur = hist[-1]
            points[lid] = cur
            if cur["usable"] and cur["p"] is not None:
                # Site state follows the most advanced alert level, then the highest score.
                if best is None or (LEVEL_RANK[cur["level"]], cur["p"]) > (LEVEL_RANK[best[1]["level"]], best[1]["p"]):
                    best = (lid, cur)
        site_state = {"p": None, "point": None, "level": "no_call"}
        if best is not None:
            site_state = {"p": best[1]["p"], "point": best[0], "level": best[1]["level"]}
        replay.append({"date": d, "points": points, "site": site_state})

    def _pick(key):
        opts = [(s[key]["date"], s[key]["p"], lid) for lid, s in loc_summaries.items() if s[key]]
        if not opts:
            return None
        # earliest date; if several, highest score
        min_date = min(o[0] for o in opts)
        best = max((o for o in opts if o[0] == min_date), key=lambda o: o[1])
        return {"date": best[0], "point": best[2], "p": best[1]}

    site_summary = {
        "locations": loc_summaries,
        "first_watch": _pick("first_watch_point"),
        "first_warning": _pick("first_warning_point"),
        "first_confirmed_warning": _pick("confirmed_warning_point"),
        "final_site": replay[-1]["site"] if replay else {"p": None, "point": None, "level": "no_call"},
    }

    return {
        "id": site_in["id"], "name": site_in["name"], "short": site_in["short"], "country": site_in["country"],
        "event_date": event_date, "motion_label": site_in["motion_label"], "note": site_in["note"],
        "rain_name": site_in["rain_name"],
        "locations": [{k: loc[k] for k in ("id", "name", "role", "track", "x", "y")} for loc in loc_meta],
        "dates": dates, "series": series, "replay": replay, "summary": site_summary,
    }


def write_site(payload: dict, site_dir: Path = SITE_DIR) -> Path:
    site_dir.mkdir(parents=True, exist_ok=True)
    out = site_dir / "data.js"
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    out.write_text("window.CREEPWATCH=" + body + ";\n", encoding="utf-8")
    return out
