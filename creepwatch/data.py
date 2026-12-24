"""Load the open InSAR and rainfall data, with causal pixel summaries.

Data: Grebby et al. (2020), Mendeley Data, DOI 10.17632/pf9x7375vd.1, CC BY 4.0.
"""

from __future__ import annotations

from datetime import datetime
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
HORIZON_DAYS = 90

# Location positions are illustrative only: the public dataset carries no coordinates.
SITES = {
    "brumadinho": {
        "name": "Brumadinho Dam I",
        "short": "Brumadinho",
        "country": "Minas Gerais, Brazil",
        "insar": "brumadinho_insar.xlsx",
        "rain": "rainfall_rola_moca.xlsx",
        "rain_name": "Rola Moça (A555)",
        "event_date": "2019-01-25",
        "motion_sign": -1.0,
        "motion_label": "away from satellite (negative LOS)",
        "note": "Dam I collapsed on 25 January 2019. The public record ends on 17 January (Track 155) and 22 January 2019 (Track 53).",
        "locations": [
            {"sheet": "Location 1", "id": "P1", "name": "Dam wall centre", "role": "Centre of the dam wall", "track": "Track 155", "x": 0.70, "y": 0.48},
            {"sheet": "Location 2", "id": "P2", "name": "Front of beach", "role": "Central front of the tailings beach", "track": "Track 155", "x": 0.56, "y": 0.34},
            {"sheet": "Location 3", "id": "P3", "name": "Rear-centre of beach", "role": "Rear-centre of the tailings beach", "track": "Track 155", "x": 0.27, "y": 0.31},
            {"sheet": "Location 4", "id": "P4", "name": "Right toe of dam wall", "role": "Right toe of the dam wall, looking toward the dam", "track": "Track 53", "x": 0.78, "y": 0.78},
            {"sheet": "Location 5", "id": "P5", "name": "Front of beach (toe)", "role": "Front of the tailings beach, Track 53", "track": "Track 53", "x": 0.52, "y": 0.68},
            {"sheet": "Location 6", "id": "P6", "name": "Rear-centre of beach", "role": "Rear-centre of the tailings beach, adjacent track", "track": "Track 53", "x": 0.32, "y": 0.60},
        ],
    },
    "sul_superior": {
        "name": "Sul Superior Dam",
        "short": "Sul Superior",
        "country": "Minas Gerais, Brazil",
        "insar": "sul_superior_insar.xlsx",
        "rain": "rainfall_cercadinho.xlsx",
        "rain_name": "Cercadinho (F501)",
        "event_date": None,
        "motion_sign": -1.0,
        "motion_label": "away from satellite (negative LOS)",
        "note": "External check only. Monitored 2017-2019; no failure occurs in this window and no ground-truth label is available. The public data carry no location coordinates.",
        "locations": [
            {"sheet": "Location W", "id": "W", "name": "Point W", "role": "Monitored sector", "track": "", "x": 0.34, "y": 0.30},
            {"sheet": "Location X", "id": "X", "name": "Point X", "role": "Monitored sector", "track": "", "x": 0.35, "y": 0.66},
            {"sheet": "Location Y", "id": "Y", "name": "Point Y", "role": "Monitored sector", "track": "", "x": 0.67, "y": 0.70},
            {"sheet": "Location Z", "id": "Z", "name": "Point Z", "role": "Monitored sector", "track": "", "x": 0.68, "y": 0.32},
        ],
    },
}


def _load_insar_sheet(ws, sign: float) -> pd.DataFrame:
    """One sheet = one monitoring point. Keep pixel-level values for quality metrics."""
    rows = ws.iter_rows(values_only=True)
    next(rows)  # title row
    header = next(rows)
    pixel_cols = [i for i, h in enumerate(header) if isinstance(h, str) and h.strip().lower().startswith("pixel")]

    dates, pixels = [], []
    for row in rows:
        if not row or not isinstance(row[0], datetime):
            continue
        vals = np.array([float(row[i]) for i in pixel_cols if i < len(row) and isinstance(row[i], (int, float))], dtype=float)
        if len(vals) < 3:
            continue
        dates.append(pd.Timestamp(row[0].date()))
        pixels.append(vals * 1000.0)  # metres -> millimetres

    pix = np.vstack(pixels)  # [passes, pixels]
    df = pd.DataFrame({"date": dates})
    df["motion"] = sign * pix.mean(axis=1)
    df["pix_sd"] = pix.std(axis=1, ddof=1)
    df["n_pix"] = pix.shape[1]

    # Causal spatial agreement: over the last 3 intervals, do pixels move with the centre?
    agree = np.full(len(df), np.nan)
    for i in range(3, len(df)):
        center_change = df["motion"].iat[i] - df["motion"].iat[i - 3]
        if abs(center_change) < 1e-9:
            agree[i] = 0.5
        else:
            pixel_change = sign * (pix[i] - pix[i - 3])  # express pixels in the motion direction
            agree[i] = float(np.mean(np.sign(pixel_change) == np.sign(center_change)))
    df["pix_agree"] = agree
    return df.sort_values("date").reset_index(drop=True)


def load_rain(path: Path, through: pd.Timestamp | None = None) -> pd.DataFrame:
    """Daily rainfall -> antecedent sums ending on each day. Missing days are zero rain."""
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    rows = ws.iter_rows(values_only=True)
    next(rows)
    records = []
    for row in rows:
        if row and isinstance(row[0], datetime):
            records.append((pd.Timestamp(row[0].date()), float(row[1] or 0.0)))

    s = pd.Series(dict(records), dtype=float).sort_index()
    end = max(s.index.max(), through if through is not None else s.index.max())
    s = s.reindex(pd.date_range(s.index.min(), end, freq="D"), fill_value=0.0)
    out = pd.DataFrame(index=s.index)
    for days in (14, 30, 60):
        out[f"rain_{days}"] = s.rolling(days, min_periods=1).sum()
    out["wet_season"] = ((out.index.month >= 11) | (out.index.month <= 3)).astype(int)
    return out


def load_site(site_id: str, raw_dir: Path = RAW) -> dict:
    """Return site metadata and a tidy pass table (one row per location per pass)."""
    cfg = SITES[site_id]
    wb = load_workbook(Path(raw_dir) / cfg["insar"], read_only=True, data_only=True)
    frames = []
    for loc in cfg["locations"]:
        df = _load_insar_sheet(wb[loc["sheet"]], cfg["motion_sign"])
        for key in ("id", "name", "role", "track", "x", "y"):
            df[key] = loc[key]
        frames.append(df)
    passes = pd.concat(frames, ignore_index=True)

    through = passes["date"].max()
    rain = load_rain(Path(raw_dir) / cfg["rain"], through=through)
    # Some passes fall on dates without a rain record (e.g. gap at series end): sums are still defined.
    passes = passes.merge(rain, left_on="date", right_index=True, how="left")
    for col in ("rain_14", "rain_30", "rain_60"):
        passes[col] = passes[col].fillna(0.0)
    passes["wet_season"] = passes["wet_season"].fillna(0).astype(int)
    passes["pas_se"] = passes["pix_sd"] / np.sqrt(passes["n_pix"])
    return {"id": site_id, **cfg, "passes": passes}


# Per-station daily rainfall features for synthetic scenarios (realistic magnitudes and seasonality).
@lru_cache(maxsize=1)
def rain_pool(raw_dir: Path = RAW) -> tuple[pd.DataFrame, ...]:
    frames = []
    for cfg in SITES.values():
        rain = load_rain(Path(raw_dir) / cfg["rain"])
        rain = load_rain(Path(raw_dir) / cfg["rain"], through=rain.index.max() + pd.Timedelta(days=12))
        frames.append(rain)
    return tuple(frames)
