# Demo video script (target: 2 min 40 s)

Format: 16:9 screen recording of the live site + a short opening title card. Calm, clear narration. Mouse movements deliberate. Do **not** call it an operational warning system.

---

### 0:00–0:20 — Hook

**Visual:** Title card over a dark map/signal motif: “CreepWatch — From millimetres to lead time. Brumadinho Dam I · 2017–2019.” Then the live dashboard at its final replay state.

**Voiceover:**
“On the 25th of January 2019, Brumadinho Dam I collapsed in Brazil. 270 people died. For seventeen months, satellites had been measuring the dam's surface in millimetres. CreepWatch asks a harder question than hindsight: what could have been known — and when?”

### 0:20–0:55 — Show the product / replay

**Visual:** The live console at its final replay state. Press “Replay” to restart from the first pass and let the timeline run briefly. Stop on **30 November 2018**. Select P1. Show 56% Warning, evidence bars, forecast window. Then move to **5 December 2018**, select P6 (51 days). Then go to **17 January 2019**, select P3 (Critical 78%, zero-crossing window around the actual collapse).

**Voiceover:**
“This is a causal replay. At every satellite pass, CreepWatch sees only data available up to that date. It combines smoothed ground motion, pixel agreement, rainfall and inverse-velocity fits in a five-member, calibrated ensemble. On the 30th of November 2018, P1 at the dam wall confirms a warning — 56 days before the collapse. P6 confirms on the 5th of December, 51 days ahead. On its final pass, 17 January, P3 hits Critical at 78%, and its inverse-velocity fit puts the zero crossing around the 28th of January. The real collapse came three days earlier.”

### 0:55–1:25 — Science and honesty

**Visual:** Click the “Validation” tab in the app header. Show the lead table, then the synthetic benchmark table, calibration chart, event-level rates and feature-importance chart. Briefly show P5/P2 “not confirmed” rows.

**Voiceover:**
“A warning is only confirmed by two consecutive passes, and it needs a credible inverse-velocity fit. Not every flag is right: P5 and P2 had single-pass warnings that never confirmed, and the backtest shows them honestly. Brumadinho is never used to fit the model or choose thresholds. On 550 held-out synthetic worlds, the ensemble reaches an AUROC of 0.79, well above the physics rule and logistic regression. But confirmed recall is 13.7 percent against 4.4 percent false warnings. This is high-precision triage, not a guarantee.”

### 1:25–1:50 — Method and limitations

**Visual:** Click the “Method” tab. Highlight the inverse-velocity equation and alert policy table. Scroll to the “Limits” panel. Then click the “Validation” tab, use “Open in replay” on Sul Superior, and briefly show the external check.

**Voiceover:**
“The physics anchor is inverse velocity: in tertiary creep, one over velocity falls toward zero as failure approaches. We train only on synthetic worlds built from that physics plus benign lookalikes — consolidation, storms, steps and noise. Thresholds are frozen before the real replay. Sul Superior is an external, unlabelled check: the model flags movement there, but we make no accuracy claim. And this is deliberately not an operational warning system — it uses line-of-sight motion only, with no pore pressure or dam geometry.”

### 1:50–2:20 — Engineering and impact

**Visual:** Quick cuts: `python -m creepwatch run` in terminal → `pytest` passing → repo file tree → live site on phone-size window (responsive layout).

**Voiceover:**
“Everything is open and reproducible: raw CC BY 4.0 data, one command to rebuild the synthetic worlds, model, benchmark and static site, and tests that prove features never look into the future. No trackers, no backend, strict content-security policy. The next step is prospective validation with geotechnical engineers and ground sensors — and asking what false-alarm rate and lead time would make a triage tool genuinely useful.”

### 2:20–2:40 — Close

**Visual:** Final shot: dashboard with Brumadinho milestones and title: “CreepWatch — From millimetres to lead time.” On-screen small text: “Research prototype · Data: Grebby et al. (2020), CC BY 4.0 · Code: MIT.”

**Voiceover:**
“Existing satellites already see more than we act on. CreepWatch is a step toward turning those millimetres into earlier, more honest conversations about risk. Thank you.”

---

## Recording checklist

- [ ] Clean browser window, 100% zoom, no personal tabs/bookmarks.
- [ ] Start at the live URL (or `http://localhost:8000`); ensure data loaded.
- [ ] Record replay clicks slowly. If using auto-play, pause at the milestones above.
- [ ] Show `pytest` passing and `python -m creepwatch run` output if time allows.
- [ ] Add captions or on-screen labels for key numbers (56 days, 51 days, 8 days, Critical 0.78).
- [ ] Export 1080p, 2–3 minutes, under 100 MB; upload to YouTube/Vimeo as unlisted/public and paste the link into Devpost.
