"""End-to-end build: data -> synthetic worlds -> model -> causal replay -> static site."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import joblib

from . import __version__
from .build_site import build_site_payload, write_site
from .data import load_site
from .features import FEATURES
from .model import (
    ARTIFACTS, CAL_KIND, KIN, MEMBER_FRACTION, MODEL_PATH, N_MEMBERS, W_POS,
    load_or_make_synthetic, score_site_pass_frame, train_and_evaluate,
)

LEVEL_LABEL = {"normal": "No alert", "watch": "Watch", "warning": "Warning", "critical": "Critical", "no_call": "No call"}


def _pct(v) -> str:
    return "—" if v is None else f"{100 * v:.1f}%"


def _results_markdown(payload: dict) -> str:
    b = payload["benchmark"]
    thr = payload["meta"]["thresholds"]
    lines = [
        "# CreepWatch results (auto-generated)",
        "",
        "Regenerate with `python -m creepwatch run`.",
        "",
        "## Frozen policy",
        "",
        f"- Watch: score ≥ **{thr['watch']:.2f}** (score only; a prompt to look).",
        f"- Warning: score ≥ **{thr['warning']:.2f}** **and** a credible inverse-velocity fit "
        f"(n ≥ {thr['min_points']}, slope < 0, R² ≥ {thr['r2_min']:.2f}, zero-crossing in {thr['tf_min']:.0f}–{thr['tf_max']:.0f} days).",
        f"- Critical: score ≥ **{thr['critical']:.2f}** with the same kinematic gate.",
        f"- A point confirms a warning on **{thr['confirm_passes']} consecutive usable passes** at Warning or Critical.",
        f"- Thresholds chosen on synthetic calibration worlds for ≤ {100 * thr['quiet_budget_warning']:.0f}% confirmed false warnings per point-record "
        f"(Warning) and ≤ {100 * thr['quiet_budget_critical']:.0f}% (Critical).",
        "",
        "## Synthetic benchmark (held-out test worlds)",
        "",
        f"{b['test']['n_rows']:,} pass rows · {b['test']['n_fail_scenarios']} failure worlds · {b['test']['n_benign_scenarios']} benign worlds · prevalence {_pct(b['test']['prevalence'])}",
        "",
        "| Method | AUROC | Average precision | Brier | ECE |",
        "|---|---:|---:|---:|---:|",
    ]
    for key, name in (("physics", "Inverse-velocity rule (no learning)"), ("logistic", "Logistic regression"), ("model", "CreepWatch ensemble")):
        m = b["metrics"][key]
        vals = [f"{m['auroc']:.3f}", f"{m['ap']:.3f}"]
        vals += ["—" if m.get(k) is None else f"{m[k]:.3f}" for k in ("brier", "ece")]
        lines.append(f"| {name} | {' | '.join(vals)} |")
    ev = b["events"]
    lines += [
        "",
        "Event-level behaviour on test worlds (confirmed = two consecutive Warning/Critical passes):",
        "",
        f"- Confirmed warning recall across failure worlds: **{_pct(ev['failure_sustained_recall'])}**",
        f"- Any Warning pass across failure worlds: **{_pct(ev['failure_any_recall'])}**",
        f"- Confirmed false-warning rate across benign worlds: **{_pct(ev['benign_sustained_rate'])}**",
        f"- Any false-warning pass across benign worlds: **{_pct(ev['benign_any_rate'])}**",
        f"- Median lead time when confirmed: **{ev['median_lead_days'] if ev['median_lead_days'] is not None else '—'} days**",
        "",
        "The synthetic worlds deliberately include slow, noisy and storm-like failures. The detector is a high-precision triage tool, not a complete early-warning guarantee.",
        "",
        "## Brumadinho causal replay",
        "",
        "| Point | First flag | Confirmed warning | Lead to 25 Jan 2019 | Peak score (level) | Final score (level) |",
        "|---|---|---|---:|---|---|",
    ]
    br = payload["sites"]["brumadinho"]
    for loc in br["locations"]:
        s = br["summary"]["locations"][loc["id"]]
        fw = s["first_warning"]["date"] if s["first_warning"] else "—"
        cw = s["confirmed_warning"]["date"] if s["confirmed_warning"] else "—"
        lead = f"{s['lead_days']} days" if s["lead_days"] is not None else "—"
        peak = "—" if s["peak_p"] is None else f"{s['peak_p']:.2f} ({LEVEL_LABEL.get(s['peak_level'], s['peak_level'])})"
        final = "—" if s["final_p"] is None else f"{s['final_p']:.2f} ({LEVEL_LABEL.get(s['final_level'], s['final_level'])})"
        lines.append(f"| {loc['id']} · {loc['name']} | {fw} | {cw} | {lead} | {peak} | {final} |")
    ss = br["summary"]
    if ss["first_confirmed_warning"]:
        c = ss["first_confirmed_warning"]
        lines += ["", f"First confirmed dam-level warning: **{c['date']}** at **{c['point']}** (score {c['p']:.2f})."]
    else:
        lines += ["", "No point produced a confirmed warning in the causal replay."]
    lines += [
        "",
        "## Sul Superior (external check, no labels)",
        "",
        "| Point | Peak score (date, level) | Final score (level) | First Warning pass |",
        "|---|---|---|---|",
    ]
    su = payload["sites"]["sul_superior"]
    for loc in su["locations"]:
        s = su["summary"]["locations"][loc["id"]]
        peak = "—" if s["peak_p"] is None else f"{s['peak_p']:.2f} ({s['peak_date']}, {LEVEL_LABEL.get(s['peak_level'], s['peak_level'])})"
        final = "—" if s["final_p"] is None else f"{s['final_p']:.2f} ({LEVEL_LABEL.get(s['final_level'], s['final_level'])})"
        first = s["first_warning"]["date"] if s["first_warning"] else "—"
        lines.append(f"| {loc['id']} · {loc['name']} | {peak} | {final} | {first} |")
    lines += ["", "Sul Superior has no failure label in this window. Point W moves in the opposite line-of-sight direction; do not read its low score as stability.", ""]
    return "\n".join(lines)


def run(force_synthetic: bool = False, verbose: bool = True) -> dict:
    """Build everything from the raw workbooks. Idempotent; deterministic seeds."""
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    if verbose:
        print("CreepWatch build", flush=True)
    syn = load_or_make_synthetic(force=force_synthetic, verbose=verbose)
    train, cal, test = syn["train"], syn["cal"], syn["test"]
    if verbose:
        print("training physics-informed ensemble ...", flush=True)
    artifact, benchmark = train_and_evaluate(train, cal, test, verbose=verbose)
    joblib.dump(artifact, MODEL_PATH)

    benchmark["training"] = {
        split: {
            "rows": int(len(df)),
            "failure_scenarios": int(df.loc[df["kind"] == "failure", "scenario"].nunique()),
            "benign_scenarios": int(df.loc[df["kind"] == "benign", "scenario"].nunique()),
        }
        for split, df in syn.items()
    }
    benchmark["model"] = {
        "name": "Physics-informed gradient-boosted ensemble",
        "members": N_MEMBERS, "features": len(FEATURES), "calibration": "Platt (sigmoid)",
        "positive_weight": W_POS, "member_fraction": MEMBER_FRACTION, "calibration_kind": CAL_KIND,
    }

    if verbose:
        print("scoring causal replays ...", flush=True)
    score_fn = lambda raw: score_site_pass_frame(artifact, raw)  # noqa: E731
    sites_in = {sid: load_site(sid) for sid in ("brumadinho", "sul_superior")}
    sites = {
        sid: build_site_payload(sites_in[sid], score_fn, artifact["thresholds"], artifact["reference"])
        for sid in ("brumadinho", "sul_superior")
    }
    pixel_obs = int(sum(int(s["passes"]["n_pix"].sum()) for s in sites_in.values()))
    meta = {
        "title": "CreepWatch", "generated": date.today().isoformat(), "version": __version__,
        "primary_site": "brumadinho", "horizon_days": 90,
        "thresholds": artifact["thresholds"], "model": benchmark["model"],
        "training": benchmark["training"], "pixel_observations": pixel_obs,
    }
    payload = {"meta": meta, "sites": sites, "benchmark": benchmark}
    out = write_site(payload)
    (ARTIFACTS / "benchmark.json").write_text(json.dumps(benchmark, indent=2), encoding="utf-8")
    (ARTIFACTS / "replay_summary.json").write_text(
        json.dumps({sid: s["summary"] for sid, s in sites.items()}, indent=2), encoding="utf-8"
    )
    docs = Path(__file__).resolve().parent.parent / "docs"
    docs.mkdir(exist_ok=True)
    (docs / "RESULTS.md").write_text(_results_markdown(payload), encoding="utf-8")

    if verbose:
        ev = benchmark["events"]
        print(f"site written: {out}", flush=True)
        print(f"thresholds: {artifact['thresholds']['watch']:.2f} / {artifact['thresholds']['warning']:.2f} / {artifact['thresholds']['critical']:.2f}", flush=True)
        print(f"synthetic test: AUROC {benchmark['metrics']['model']['auroc']:.3f}, AP {benchmark['metrics']['model']['ap']:.3f}, "
              f"failure confirmed {100 * ev['failure_sustained_recall']:.1f}%, benign confirmed {100 * ev['benign_sustained_rate']:.1f}%", flush=True)
        for sid in ("brumadinho", "sul_superior"):
            s = sites[sid]["summary"]
            print(f"{sid}: first confirmed warning = {s['first_confirmed_warning']}", flush=True)
    return payload
