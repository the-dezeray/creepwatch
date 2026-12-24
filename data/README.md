# Data

These files are redistributed unmodified from:

> Grebby, S., Sowter, A., Gluyas, J., Toll, D., Gee, D., Athab, A., & Girindran, R. (2020).
> *Additional Data for "Advanced analysis of satellite data reveals ground deformation precursors to the Brumadinho Tailings Dam collapse".*
> Mendeley Data, V1. DOI: [10.17632/pf9x7375vd.1](https://doi.org/10.17632/pf9x7375vd.1)
> Licence: **CC BY 4.0**.

Associated paper: Grebby et al. (2021), *Communications Earth & Environment* 2, 2. https://doi.org/10.1038/s43247-020-00079-2

`manifest.json` records byte sizes, SHA-256 hashes and the Mendeley file IDs.

| File | What it is |
|---|---|
| `raw/brumadinho_insar.xlsx` | Brumadinho Dam I: 6 representative point time-series, 44 Sentinel-1 passes each (Aug 2017–Jan 2019), each built from 25–46 pixels. 12-day cadence; two adjacent descending tracks. |
| `raw/sul_superior_insar.xlsx` | Sul Superior: 4 representative point time-series, 58 passes each (Jun 2017–Jun 2019), 64–208 pixels per point. No failure in this window and no ground-truth label. |
| `raw/rainfall_rola_moca.xlsx` | Daily rainfall at Rola Moça (A555), 15 km from Brumadinho. |
| `raw/rainfall_cercadinho.xlsx` | Daily rainfall at Cercadinho (F501), near Sul Superior. |
| `raw/brumadinho_published_analysis.xlsx` | The authors' retrospective inverse-velocity table and sensitivity analysis. **Not used as a model input**; kept for provenance. |

## How CreepWatch reads the displacement sheets

- Each sheet is one monitoring point. Only columns whose header starts with `Pixel` are used.
- Values are converted from metres to millimetres. `motion = -mean(pixel LOS displacement)`, so positive motion is away from the satellite. This is the direction in which Dam I failed; it is a modelling convention, not a universal rule.
- `pix_sd` is the spread across pixels at a pass; `pix_se = pix_sd / sqrt(n_pix)`.
- `pix_agree` is the fraction of pixels whose change over the last three intervals has the same sign as the centre's change (in the motion convention).
- Antecedent rainfall sums (`rain_14`, `rain_30`, `rain_60`) end on the pass date. The wet season is November–March.
- No coordinates or pixel polygons are published, so dashboard positions are schematic and illustrative only.

## Limits worth remembering

- The public record has one labelled failure (Brumadinho) and one external, unlabelled site (Sul Superior). This is a case-study prototype, not a validated operational warning system.
- Displacement is line-of-sight InSAR. It is not pore pressure, dam geometry, or a stability analysis.
- The real InSAR series are noisy; causal detection is harder than the retrospective inverse-velocity analysis in the paper.
