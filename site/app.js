(() => {
  "use strict";

  const D = window.CREEPWATCH;
  if (!D || !D.sites) {
    document.getElementById("replayNote").textContent = "No data found. Run: python -m creepwatch run";
    return;
  }

  const $ = (id) => document.getElementById(id);
  const RANK = { no_call: -1, normal: 0, watch: 1, warning: 2, critical: 3 };
  const LEVEL_LABEL = { normal: "No alert", watch: "Watch", warning: "Warning", critical: "Critical", no_call: "No call" };
  const REDUCED = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const COLORS = {
    text: "#edf4f8", muted: "#a3b6c2", faint: "#718896", grid: "rgba(164,196,214,.10)",
    accent: "#55e6c4", accent2: "#7fc7ff", watch: "#f3cf6a", warning: "#ffaa5c", critical: "#ff7373",
  };
  const FEATURE_LABELS = {
    vel_short: "Recent smoothed speed", accel: "Acceleration (curvature)", vel_long: "4-month velocity",
    vel_delta: "Speed above trend", vel_ratio: "Speed / long-run speed", iv_slope: "Inverse-velocity slope",
    iv_r2: "Inverse-velocity fit", iv_tf_days: "Inverse-velocity time-to-zero", iv_n: "Inverse-velocity points",
    iv4_slope: "1/v slope (4-pass slope)", iv4_r2: "1/v fit (4-pass slope)", iv4_tf_days: "1/v time-to-zero (4-pass)",
    iv4_n: "1/v points (4-pass)", iv6_slope: "1/v slope (6-pass slope)", iv6_r2: "1/v fit (6-pass slope)",
    iv6_tf_days: "1/v time-to-zero (6-pass)", iv6_n: "1/v points (6-pass)", rate_recent: "Recent displacement rate",
    rate_change: "Rate change vs prior window", pix_agree: "Pixel agreement", pix_se: "Pixel standard error",
    drift_snr: "Signal-to-noise of drift", rain_14: "Rain, last 14 days", rain_30: "Rain, last 30 days",
    rain_60: "Rain, last 60 days", wet_season: "Wet season indicator",
  };

  const state = { siteId: null, locId: null, idx: 0, timer: null, playing: false };
  let motionChart = null, riskChart = null, calChart = null;
  let markerEls = {}, stripEls = {};

  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  const pct = (v) => (v == null || Number.isNaN(v) ? "—" : `${Math.round(v * 100)}%`);
  const pctWhole = (v) => (v == null || Number.isNaN(v) ? "—" : `${Math.round(v * 100)}<small>%</small>`);
  const fmtDate = (iso, short = false) => {
    if (!iso) return "—";
    const d = new Date(`${iso}T00:00:00`);
    const opts = short ? { day: "numeric", month: "short" } : { day: "numeric", month: "short", year: "numeric" };
    return d.toLocaleDateString("en-GB", opts);
  };
  const addDays = (iso, days) => {
    const d = new Date(`${iso}T00:00:00`);
    d.setDate(d.getDate() + Math.round(days));
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  };
  const tickDate = (iso) => {
    const d = new Date(`${iso}T00:00:00`);
    if (Number.isNaN(d.getTime())) return iso;
    return `${d.toLocaleDateString("en-GB", { month: "short" })} '${String(d.getFullYear()).slice(-2)}`;
  };
  const levelLabel = (lv) => LEVEL_LABEL[lv] || "No call";
  const maxLevel = (rec) => {
    let best = "no_call";
    for (const id of Object.keys(rec.points || {})) {
      const lv = rec.points[id] && rec.points[id].level ? rec.points[id].level : "no_call";
      if (RANK[lv] > RANK[best]) best = lv;
    }
    return best;
  };
  const site = () => D.sites[state.siteId];

  function chartDefaults() {
    if (!window.Chart) return;
    Chart.defaults.font.family = "Manrope, system-ui, sans-serif";
    Chart.defaults.font.size = 11;
    Chart.defaults.color = COLORS.muted;
    Chart.defaults.animation = false;
    Chart.defaults.plugins.legend.display = false;
    Chart.defaults.plugins.tooltip.backgroundColor = "rgba(7,18,27,.96)";
    Chart.defaults.plugins.tooltip.borderColor = "rgba(164,196,214,.25)";
    Chart.defaults.plugins.tooltip.borderWidth = 1;
    Chart.defaults.plugins.tooltip.titleColor = COLORS.text;
    Chart.defaults.plugins.tooltip.bodyColor = COLORS.muted;
    Chart.defaults.plugins.tooltip.padding = 10;
    Chart.defaults.plugins.tooltip.cornerRadius = 9;
    Chart.defaults.plugins.tooltip.displayColors = false;
  }

  function axis(extra = {}) {
    return Object.assign({
      grid: { color: COLORS.grid, drawTicks: false },
      border: { display: false },
      ticks: { color: COLORS.faint, maxTicksLimit: 6, padding: 8, font: { family: "JetBrains Mono", size: 10 } },
    }, extra);
  }

  function destroyCharts() {
    for (const key of ["motionChart", "riskChart"]) {
      if (window[key] && typeof window[key].destroy === "function") window[key].destroy();
    }
    if (motionChart) { motionChart.destroy(); motionChart = null; }
    if (riskChart) { riskChart.destroy(); riskChart = null; }
  }

  /* ---------- replay controls ---------- */

  function buildMarkers() {
    const s = site();
    $("pointLayer").innerHTML = "";
    $("pointStrip").innerHTML = "";
    markerEls = {};
    stripEls = {};
    for (const loc of s.locations) {
      const mark = document.createElement("button");
      mark.type = "button";
      mark.className = "pmark";
      mark.style.left = `${loc.x * 100}%`;
      mark.style.top = `${loc.y * 100}%`;
      mark.innerHTML = `<span class="pm-id">${loc.id}</span><span class="pm-tip"></span>`;
      mark.addEventListener("click", () => selectPoint(loc.id));
      $("pointLayer").appendChild(mark);
      markerEls[loc.id] = mark;

      const strip = document.createElement("button");
      strip.type = "button";
      strip.className = "strip-btn";
      strip.innerHTML = `<span><span class="strip-id"><i class="strip-dot"></i>${loc.id}</span><span class="strip-sub"></span></span><span class="strip-val">—</span>`;
      strip.addEventListener("click", () => selectPoint(loc.id));
      $("pointStrip").appendChild(strip);
      stripEls[loc.id] = { root: strip, dot: strip.querySelector(".strip-dot"), val: strip.querySelector(".strip-val"), sub: strip.querySelector(".strip-sub") };
    }
  }

  function selectSite(id) {
    pause();
    state.siteId = id;
    const s = site();
    state.locId = s.locations[0].id;
    state.idx = s.dates.length - 1;
    document.querySelectorAll(".seg").forEach((b) => {
      const on = b.dataset.site === id;
      b.classList.toggle("active", on);
      b.setAttribute("aria-pressed", on ? "true" : "false");
    });
    $("dateSlider").max = String(s.dates.length - 1);
    $("dateSlider").value = String(state.idx);
    destroyCharts();
    buildMarkers();
    render();
  }

  function selectPoint(id) {
    if (!site().locations.some((l) => l.id === id)) return;
    state.locId = id;
    render();
  }

  function pause() {
    if (state.timer) {
      clearInterval(state.timer);
      state.timer = null;
    }
    state.playing = false;
    updatePlayLabel();
  }

  function updatePlayLabel() {
    if (!state.siteId) return;
    const last = site().dates.length - 1;
    const btn = $("playBtn");
    if (state.playing) btn.textContent = "Pause";
    else btn.textContent = state.idx >= last ? "Replay from start" : "Play replay";
  }

  function togglePlay() {
    const s = site();
    const last = s.dates.length - 1;
    if (state.playing) { pause(); return; }
    if (state.idx >= last) { state.idx = 0; $("dateSlider").value = "0"; render(); }
    state.playing = true;
    updatePlayLabel();
    state.timer = setInterval(() => {
      if (state.idx >= s.dates.length - 1) { pause(); return; }
      state.idx += 1;
      $("dateSlider").value = String(state.idx);
      render();
      if (state.idx >= s.dates.length - 1) pause();
    }, REDUCED ? 900 : 460);
  }

  /* ---------- rendering ---------- */

  function render() {
    const s = site();
    const rec = s.replay[state.idx];
    const date = rec.date;
    $("dateOut").textContent = fmtDate(date);
    $("dateSlider").value = String(state.idx);
    $("replayNote").textContent = `${s.note} At this decision date, only passes dated on or before ${fmtDate(date)} are visible.`;
    $("siteName").textContent = s.name;
    updatePlayLabel();

    const siteLv = rec.site.level || "no_call";
    const siteStatus = $("siteStatus");
    siteStatus.dataset.level = siteLv;
    siteStatus.textContent = siteLv === "no_call" ? "No call" : levelLabel(siteLv);
    $("siteRisk").innerHTML = rec.site.p == null ? "—" : pctWhole(rec.site.p);
    const top = rec.site.point ? rec.points[rec.site.point] : null;
    const topLoc = rec.site.point ? s.locations.find((l) => l.id === rec.site.point) : null;
    $("siteRiskRange").textContent = top ? `90-day range ${pct(top.p_lo)}–${pct(top.p_hi)}` : "—";
    $("siteRiskPoint").textContent = top && topLoc
      ? `Most advanced alert: ${topLoc.id} · ${topLoc.name.toLowerCase()} · calibrated score`
      : "No point has a usable pass yet";

    updatePointMarks(rec);
    updateDetail(rec, s);
    updateCharts(rec);
    updateMilestones(rec, s);
  }

  function updatePointMarks(rec) {
    const s = site();
    for (const loc of s.locations) {
      const st = rec.points[loc.id];
      const lv = st ? st.level : "no_call";
      const p = st ? st.p : null;
      const label = st && st.pass_date ? `${fmtDate(st.pass_date, true)} · ${pct(p)} · ${levelLabel(lv)}` : "No pass on or before this date";
      const mark = markerEls[loc.id];
      mark.dataset.level = lv;
      mark.classList.toggle("selected", loc.id === state.locId);
      mark.setAttribute("aria-label", `${loc.id}, ${loc.name}: ${levelLabel(lv)}, risk ${pct(p)}`);
      mark.setAttribute("aria-pressed", loc.id === state.locId ? "true" : "false");
      mark.querySelector(".pm-tip").textContent = st && st.pass_date ? `${pct(p)} · ${levelLabel(lv)}` : "No pass yet";

      const strip = stripEls[loc.id];
      strip.root.classList.toggle("selected", loc.id === state.locId);
      strip.dot.dataset.level = lv;
      strip.val.textContent = st && st.pass_date ? pct(p) : "—";
      strip.sub.textContent = st && st.pass_date ? `${levelLabel(lv)} · ${fmtDate(st.pass_date, true)}` : "No pass yet";
    }
  }

  function updateDetail(rec, s) {
    const loc = s.locations.find((l) => l.id === state.locId);
    const st = rec.points[state.locId];
    $("pointEyebrow").textContent = `Selected point · ${loc.id}${loc.track ? ` · ${loc.track}` : ""}`;
    $("pointName").textContent = loc.name;
    const status = $("pointStatus");
    const lv = st ? st.level : "no_call";
    status.dataset.level = lv;
    status.textContent = levelLabel(lv);
    $("pointP").innerHTML = st && st.p != null ? pctWhole(st.p) : "—";

    $("pointRange").textContent = st && st.p != null ? `range ${pct(st.p_lo)}–${pct(st.p_hi)}` : "no usable score";
    $("pointPassDate").textContent = st && st.pass_date ? fmtDate(st.pass_date) : "—";
    $("pointMotion").textContent = st && st.motion != null ? `${st.motion >= 0 ? "+" : ""}${st.motion.toFixed(1)} mm` : "—";
    $("pointAgree").textContent = st && st.pix_agree != null ? `${Math.round(st.pix_agree * 100)}%` : "—";

    const fb = $("forecastBox");
    const fm = $("forecastMain");
    const fs = $("forecastSub");
    if (!st || !st.pass_date) {
      fb.dataset.state = "none";
      fm.textContent = "No pass yet for this point.";
      fs.textContent = "No inverse-velocity fit can be evaluated before the track's first pass on or before this date.";
    } else if (!st.usable) {
      fb.dataset.state = "none";
      fm.textContent = "Insufficient recent data for a call.";
      fs.textContent = "CreepWatch waits for at least four recent, usable passes with a stable pixel footprint. Poor data means no call, not a confident zero.";
    } else if (st.forecast) {
      const f = st.forecast;
      const zero = addDays(st.pass_date, f.tf_days);
      const lo = addDays(st.pass_date, f.lo);
      const hi = addDays(st.pass_date, f.hi);
      const late = f.tf_days <= 30;
      fb.dataset.state = late ? "near" : "valid";
      fm.innerHTML = f.tf_days <= 0
        ? `Fitted zero-crossing passed <b>${Math.abs(Math.round(f.tf_days))} days</b> before this pass.`
        : `Fitted zero-crossing in <b>≈ ${Math.round(f.tf_days)} days</b> → ${fmtDate(zero)}.`;
      fs.textContent = `90% regression window ${fmtDate(lo, true)} – ${fmtDate(hi, true)} · fit R² ${f.r2.toFixed(2)} · ${f.n} smoothed velocities · ${f.method}. Timing is separate from the risk score.`;
    } else {
      fb.dataset.state = "none";
      fm.textContent = "No credible inverse-velocity fit yet.";
      fs.textContent = "Timing stays silent until at least four recent positive smoothed velocities form a coherent line (R² ≥ 0.35).";
    }

    const drivers = $("drivers");
    drivers.innerHTML = "";
    const list = st && st.usable && st.drivers && st.drivers.length ? st.drivers : [];
    if (!list.length) {
      drivers.appendChild(driverRow({ label: st && st.usable ? "No strong precursor yet" : "Waiting for usable data", detail: st && st.usable ? "evidence below the reference band" : "not enough recent passes", strength: 0 }, true));
      return;
    }
    for (const item of list.slice(0, 5)) drivers.appendChild(driverRow(item, item.strength < 0.08));
  }

  function driverRow(item, neutral) {
    const row = document.createElement("div");
    row.className = `driver${neutral ? " driver-neutral" : ""}`;
    const label = document.createElement("span");
    label.className = "driver-label";
    label.textContent = item.label;
    const detail = document.createElement("span");
    detail.className = "driver-detail";
    detail.textContent = item.detail;
    const prog = document.createElement("progress");
    prog.max = 100;
    prog.value = Math.round(clamp(item.strength, 0, 1) * 100);
    row.append(label, detail, prog);
    return row;
  }

  function makeMotionChart() {
    if (motionChart) return motionChart;
    const ctx = $("motionChart").getContext("2d");
    motionChart = new Chart(ctx, {
      type: "line",
      data: { labels: [], datasets: [
        { label: "±1 SE upper", data: [], borderWidth: 0, pointRadius: 0, fill: false, tension: 0.2 },
        { label: "±1 SE lower", data: [], borderWidth: 0, pointRadius: 0, fill: "-1", backgroundColor: "rgba(85,230,196,.12)", tension: 0.2 },
        { label: "Motion toward failure", data: [], borderColor: COLORS.accent, backgroundColor: COLORS.accent, borderWidth: 2.4, pointRadius: 0, pointHoverRadius: 4, pointBackgroundColor: "#07121b", pointBorderColor: COLORS.accent, pointBorderWidth: 2, fill: false, tension: 0.22, spanGaps: true },
      ] },
      options: {
        responsive: true, maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
        scales: { x: axis({ grid: { display: false }, ticks: { color: COLORS.faint, maxTicksLimit: 6, maxRotation: 0, autoSkip: true, font: { family: "JetBrains Mono", size: 10 }, callback(value) { return tickDate(this.getLabelForValue(value)); } } }), y: axis() },
        plugins: { tooltip: { filter: (item) => item.datasetIndex === 2, callbacks: {
          title: (items) => fmtDate(motionChart.data.labels[items[0].dataIndex]),
          label: (item) => `Motion: ${Number(item.parsed.y).toFixed(2)} mm`,
        } } },
      },
    });
    return motionChart;
  }

  function makeRiskChart() {
    if (riskChart) return riskChart;
    const ctx = $("riskChart").getContext("2d");
    const T = D.meta.thresholds;
    riskChart = new Chart(ctx, {
      type: "line",
      data: { labels: [], datasets: [
        { label: "Upper band", data: [], borderWidth: 0, pointRadius: 0, fill: false, tension: 0.2 },
        { label: "Lower band", data: [], borderWidth: 0, pointRadius: 0, fill: "-1", backgroundColor: "rgba(85,230,196,.12)", tension: 0.2 },
        { label: "Watch threshold", data: [], borderColor: "rgba(243,207,106,.55)", borderWidth: 1, borderDash: [4, 5], pointRadius: 0, fill: false },
        { label: "Warning threshold", data: [], borderColor: "rgba(255,170,92,.6)", borderWidth: 1, borderDash: [4, 5], pointRadius: 0, fill: false },
        { label: "Critical threshold", data: [], borderColor: "rgba(255,115,115,.65)", borderWidth: 1, borderDash: [4, 5], pointRadius: 0, fill: false },
        { label: "Risk score", data: [], borderColor: COLORS.accent, backgroundColor: COLORS.accent, borderWidth: 2.4, pointRadius: 0, pointHoverRadius: 4, pointBackgroundColor: "#07121b", pointBorderColor: COLORS.accent, pointBorderWidth: 2, fill: false, tension: 0.22, spanGaps: true },
      ] },
      options: {
        responsive: true, maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
        scales: {
          x: axis({ grid: { display: false }, ticks: { color: COLORS.faint, maxTicksLimit: 6, maxRotation: 0, autoSkip: true, font: { family: "JetBrains Mono", size: 10 }, callback(value) { return tickDate(this.getLabelForValue(value)); } } }),
          y: axis({ min: 0, max: 1, ticks: { color: COLORS.faint, stepSize: 0.25, padding: 8, callback: (v) => `${Math.round(v * 100)}%`, font: { family: "JetBrains Mono", size: 10 } } }),
        },
        plugins: { tooltip: { filter: (item) => item.datasetIndex === 5, callbacks: {
          title: (items) => fmtDate(riskChart.data.labels[items[0].dataIndex]),
          label: (item) => `Risk score: ${pct(item.parsed.y)}`,
        } } },
      },
    });
    return riskChart;
  }

  function updateCharts(rec) {
    const s = site();
    const series = (s.series[state.locId] || []).filter((p) => p.date <= rec.date);
    const labels = series.map((p) => p.date);

    // Motion chart
    const mc = makeMotionChart();
    mc.data.labels = labels;
    mc.data.datasets[0].data = series.map((p) => (p.motion == null || p.pix_se == null ? null : +(p.motion + p.pix_se).toFixed(3)));
    mc.data.datasets[1].data = series.map((p) => (p.motion == null || p.pix_se == null ? null : +(p.motion - p.pix_se).toFixed(3)));
    mc.data.datasets[2].data = series.map((p) => (p.motion == null ? null : +p.motion.toFixed(3)));
    mc.data.datasets[2].pointRadius = series.length ? series.map((_, i) => (i === series.length - 1 ? 4 : 0)) : 0;
    mc.update("none");

    // Risk chart
    const rc = makeRiskChart();
    const T = D.meta.thresholds;
    rc.data.labels = labels;
    rc.data.datasets[0].data = series.map((p) => (p.usable && p.p_hi != null ? +p.p_hi.toFixed(3) : null));
    rc.data.datasets[1].data = series.map((p) => (p.usable && p.p_lo != null ? +p.p_lo.toFixed(3) : null));
    rc.data.datasets[2].data = labels.map(() => T.watch);
    rc.data.datasets[3].data = labels.map(() => T.warning);
    rc.data.datasets[4].data = labels.map(() => T.critical);
    rc.data.datasets[5].data = series.map((p) => (p.usable && p.p != null ? +p.p.toFixed(3) : null));
    rc.data.datasets[5].pointRadius = series.length ? series.map((_, i) => (i === series.length - 1 ? 4 : 0)) : 0;
    rc.update("none");

    $("motionLegend").textContent = `${state.locId} · ${s.motion_label || "toward failure"}`;
    $("riskEventNote").textContent = s.event_date ? `Actual collapse: ${fmtDate(s.event_date)}.` : "No labelled failure in this record.";
    $("riskEventNote").title = labels.length ? `Passes: ${labels[0]} → ${labels[labels.length - 1]}` : "";
  }

  function updateMilestones(rec, s) {
    const sum = s.summary;
    const date = rec.date;
    const isReached = (m) => Boolean(m && m.date && m.date <= date);
    const cards = [];
    const mw = sum.first_watch, mf = sum.first_warning, mc = sum.first_confirmed_warning;
    cards.push({
      label: "First watch", state: isReached(mw) ? "reached" : "future",
      value: isReached(mw) ? fmtDate(mw.date) : "—",
      sub: isReached(mw) ? `${mw.point} · watch at ${pct(mw.p)}` : "No point has crossed Watch yet",
    });
    cards.push({
      label: "First single-pass warning", state: isReached(mf) ? "warn-reached" : "future",
      value: isReached(mf) ? fmtDate(mf.date) : "—",
      sub: isReached(mf) ? `${mf.point} · not yet confirmed` : "No point has crossed Warning yet",
    });
    cards.push({
      label: "Confirmed warning", state: isReached(mc) ? "warn-reached" : "future",
      value: isReached(mc) ? fmtDate(mc.date) : "—",
      sub: isReached(mc) ? `${mc.point} · second consecutive pass` : "Needs two consecutive warning passes",
    });
    if (s.event_date) {
      const days = Math.round((new Date(`${s.event_date}T00:00:00`) - new Date(`${date}T00:00:00`)) / 86400000);
      cards.push({ label: "Collapse", state: "warn-reached", value: fmtDate(s.event_date), sub: `${days} days after this pass` });
    } else {
      cards.push({ label: "Record ends", state: date >= s.dates[s.dates.length - 1] ? "reached" : "future", value: fmtDate(s.dates[s.dates.length - 1]), sub: "No labelled failure in this window" });
    }
    $("milestones").innerHTML = cards.map((c) => `<div class="milestone ${c.state}"><div class="ms-label"><i></i>${c.label}</div><div class="ms-value">${c.value}</div><div class="ms-sub">${c.sub}</div></div>`).join("");
  }

  /* ---------- static sections ---------- */

  function buildLeadTable() {
    const s = D.sites[D.meta.primary_site];
    const rows = s.locations.map((loc) => {
      const sm = s.summary.locations[loc.id] || {};
      const confDate = sm.confirmed_warning ? sm.confirmed_warning.date : null;
      const flagDate = sm.first_warning ? sm.first_warning.date : null;
      const lead = sm.lead_days;
      const peak = sm.peak_level || "no_call";
      return `<div class="lead-row">
        <div class="lead-id">${loc.id}</div>
        <div class="lead-name">${loc.name}<small>${loc.track || loc.role}</small></div>
        <div class="lead-cell ${confDate ? "" : "none"}"><b>${confDate ? fmtDate(confDate, true) : "—"}</b>${flagDate ? `first flag ${fmtDate(flagDate, true)}` : "no warning flag"}</div>
        <div class="lead-cell lead-time ${lead == null ? "none" : ""}"><b>${lead == null ? "—" : `${lead} days`}</b>${lead == null ? "not confirmed" : "before collapse"}</div>
        <div class="lead-cell lead-hide"><span class="level-chip" data-level="${peak}">${levelLabel(peak)}</span></div>
      </div>`;
    }).join("");
    $("leadTable").innerHTML = `<div class="lead-head"><span>Point</span><span>Monitoring point</span><span>Confirmed warning</span><span>Lead time</span><span class="lead-hide">Peak level</span></div>${rows}`;
  }

  function buildBenchmark() {
    const b = D.benchmark;
    const rows = [
      { key: "physics", name: "Inverse-velocity rule", sub: "1/v zero-crossing rule · no learning", m: b.metrics.physics },
      { key: "logistic", name: "Logistic regression", sub: "same features · calibrated on synthetic data", m: b.metrics.logistic },
      { key: "model", name: "CreepWatch", sub: "gradient-boosted ensemble · calibrated", m: b.metrics.model, main: true },
    ];
    const best = {};
    for (const k of ["auroc", "ap", "brier", "ece"]) {
      let val = null, lowerBetter = k === "brier" || k === "ece";
      for (const r of rows) {
        const x = r.m[k];
        if (x == null) continue;
        if (val == null || (lowerBetter ? x < val : x > val)) val = x;
      }
      best[k] = val;
    }
    const cell = (r, k, digits) => {
      const x = r.m[k];
      if (x == null) return `<span class="bench-val">—</span>`;
      const isBest = best[k] != null && Math.abs(x - best[k]) < 1e-12;
      return `<span class="bench-val ${isBest ? "best" : ""}">${x.toFixed(digits)}</span>`;
    };
    $("benchTable").innerHTML = `<div class="bench-head"><span>Method</span><span>AUROC ↑</span><span>AP ↑</span><span>Brier ↓</span><span>ECE ↓</span></div>` +
      rows.map((r) => `<div class="bench-row ${r.main ? "main" : ""}"><div class="bench-name">${r.name}<small>${r.sub}</small></div>${cell(r, "auroc", 3)}${cell(r, "ap", 3)}${cell(r, "brier", 3)}${cell(r, "ece", 3)}</div>`).join("");
    $("benchRows").textContent = `${b.test.n_rows.toLocaleString()} rows · ${b.test.n_fail_scenarios} failure / ${b.test.n_benign_scenarios} benign worlds`;

    const ev = b.events;
    const stats = [
      [`${pct(ev.failure_sustained_recall)}`, "of failure worlds produced a confirmed warning (two consecutive passes) before the event."],
      [`${pct(ev.benign_sustained_rate)}`, "of benign worlds produced any confirmed false warning over their whole record."],
      [`${ev.median_lead_days == null ? "—" : `${ev.median_lead_days} days`}`, "median lead time when a failure world did confirm; later alerts are easier, early ones are rare."],
      [`${pct(ev.failure_any_recall)}`, "of failure worlds produced at least one Warning pass (single-pass recall)."],
    ];
    $("eventStats").innerHTML = stats.map(([a, d]) => `<div class="stat-line"><b>${a}</b><span>${d}</span></div>`).join("");

    const imp = b.importance || [];
    const maxImp = Math.max(...imp.map((x) => x.drop), 1e-9);
    $("importanceBars").innerHTML = imp.slice(0, 10).map((x) => `<div class="imp-item"><span class="imp-name" title="${x.feature}">${x.label}</span><progress max="100" value="${Math.round((x.drop / maxImp) * 100)}"></progress><span class="imp-val">${x.drop.toFixed(3)}</span></div>`).join("");

    // Reliability chart
    const cal = b.calibration;
    if (cal && window.Chart) {
      const ctx = $("calChart").getContext("2d");
      calChart = new Chart(ctx, {
        type: "scatter",
        data: { datasets: [
          { label: "Calibration curve", data: cal.pred.map((p, i) => ({ x: p, y: cal.observed[i] })), showLine: true, borderColor: COLORS.accent, backgroundColor: COLORS.accent, borderWidth: 2, pointRadius: 3, pointHoverRadius: 4, tension: 0.25 },
          { label: "Perfect calibration", data: [{ x: 0, y: 0 }, { x: 1, y: 1 }], showLine: true, borderColor: "rgba(164,196,214,.35)", borderDash: [4, 5], borderWidth: 1, pointRadius: 0 },
        ] },
        options: {
          responsive: true, maintainAspectRatio: false,
          scales: {
            x: axis({ min: 0, max: 1, title: { display: true, text: "Predicted risk", color: COLORS.faint, font: { size: 10 } }, ticks: { color: COLORS.faint, stepSize: 0.25, callback: (v) => `${Math.round(v * 100)}%`, font: { family: "JetBrains Mono", size: 9 } } }),
            y: axis({ min: 0, max: 1, title: { display: true, text: "Observed frequency", color: COLORS.faint, font: { size: 10 } }, ticks: { color: COLORS.faint, stepSize: 0.25, callback: (v) => `${Math.round(v * 100)}%`, font: { family: "JetBrains Mono", size: 9 } } }),
          },
          plugins: { tooltip: { callbacks: { label: (item) => item.datasetIndex === 0 ? `Predicted ${pct(item.parsed.x)} · observed ${pct(item.parsed.y)}` : "Perfect calibration" } } },
        },
      });
    }
  }

  function buildExternal() {
    const s = D.sites.sul_superior;
    $("sulNote").textContent = s.note || "";
    const lastIdx = s.dates.length - 1;
    const rec = s.replay[lastIdx];
    $("sulCards").innerHTML = s.locations.map((loc) => {
      const st = rec.points[loc.id];
      const sm = s.summary.locations[loc.id] || {};
      const pk = sm.peak_p == null ? "—" : pct(sm.peak_p);
      const peakDate = sm.peak_date ? fmtDate(sm.peak_date, true) : "—";
      const p = st && st.p ? pct(st.p) : "—";
      const lv = st && st.level ? st.level : "no_call";
      const note = loc.id === "W"
        ? "Moves toward the satellite: under the negative-LOS convention this reads as inward, so its score is not evidence of stability."
        : (sm.first_warning ? `First Warning ${fmtDate(sm.first_warning.date, true)}; peak ${pk} around ${peakDate}.` : `No Warning pass in the record; peak ${pk} around ${peakDate}.`);
      return `<div class="sul-card"><div class="sul-top"><span>${loc.id} · ${loc.name}</span><span class="level-chip" data-level="${lv}">${levelLabel(lv)}</span></div><p>Latest score <b>${p}</b> on ${st && st.pass_date ? fmtDate(st.pass_date, true) : "—"}. ${note}</p></div>`;
    }).join("");
  }

  function buildMethod() {
    const T = D.meta.thresholds;
    $("polWatch").textContent = `score ≥ ${T.watch.toFixed(2)}`;
    $("polWarning").textContent = `score ≥ ${T.warning.toFixed(2)}`;
    $("polCritical").textContent = `score ≥ ${T.critical.toFixed(2)}`;
    $("thresholdLegend").textContent = `Watch ≥ ${T.watch.toFixed(2)} · Warning ≥ ${T.warning.toFixed(2)} · Critical ≥ ${T.critical.toFixed(2)}`;
  }

  function init() {
    chartDefaults();
    buildLeadTable();
    buildBenchmark();
    buildExternal();
    buildMethod();

    document.querySelectorAll(".seg").forEach((btn) => btn.addEventListener("click", () => selectSite(btn.dataset.site)));
    $("playBtn").addEventListener("click", togglePlay);
    $("dateSlider").addEventListener("input", (e) => {
      pause();
      state.idx = clamp(Number(e.target.value), 0, site().dates.length - 1);
      render();
    });
    $("openSulBtn").addEventListener("click", () => {
      selectSite("sul_superior");
      $("replay").scrollIntoView({ behavior: REDUCED ? "auto" : "smooth", block: "start" });
    });
    document.addEventListener("keydown", (e) => {
      if (e.code === "Space" && document.activeElement === document.body) {
        e.preventDefault();
        togglePlay();
      }
    });
    const params = new URLSearchParams(window.location.search);
    const wantedSite = params.get("site");
    const initialSite = wantedSite && D.sites[wantedSite] ? wantedSite : D.meta.primary_site;
    selectSite(initialSite);
    const wantedPoint = params.get("point");
    const wantedDate = params.get("date");
    if ((wantedPoint && site().locations.some((l) => l.id === wantedPoint)) || wantedDate) {
      if (wantedPoint && site().locations.some((l) => l.id === wantedPoint)) state.locId = wantedPoint;
      if (wantedDate) {
        const at = site().dates.findIndex((d) => d >= wantedDate);
        state.idx = at >= 0 ? at : site().dates.length - 1;
      }
      $("dateSlider").value = String(state.idx);
      render();
    }
  }

  init();
})();
