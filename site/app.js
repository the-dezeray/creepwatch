(() => {
  "use strict";

  const D = window.CREEPWATCH;
  const $ = (id) => document.getElementById(id);
  const qsa = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  if (!D || !D.sites) {
    $("replayNote").textContent = "No data found. Run: python -m creepwatch run";
    return;
  }

  const RANK = { no_call: -1, normal: 0, watch: 1, warning: 2, critical: 3 };
  const LEVEL_LABEL = { normal: "No alert", watch: "Watch", warning: "Warning", critical: "Critical", no_call: "No call" };
  const REDUCED = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const MONO = '"IBM Plex Mono", ui-monospace, monospace';
  const SANS = '"IBM Plex Sans", system-ui, sans-serif';
  const C = {
    ink: "#172126", ink2: "#37464e", muted: "#5f6f77", faint: "#849398",
    grid: "#e7eced", zero: "#c6d1d5", axis: "#c8d2d6",
    brand: "#133b4d", brand2: "#1c566e", band: "rgba(28,86,110,.13)",
    critical: "#b13832", warning: "#bd571a", watch: "#9a6e10",
  };
  const DRIVER_ICONS = {
    "Motion rate": "trending-up", "Acceleration": "activity", "Inverse velocity": "chart-line",
    "Spatial coherence": "layers", "Rainfall loading": "cloud-rain",
  };
  const SHORT_FEATURES = {
    vel_long: "Long-run velocity", rate_change: "Rate acceleration", rate_recent: "Recent rate", vel_ratio: "Speed ratio",
    vel_delta: "Speed above trend", iv_n: "1/v points", rain_60: "Rain, 60 d", pix_agree: "Pixel agreement",
    iv6_slope: "1/v slope (6-pass)", vel_short: "Recent speed", pix_se: "Pixel error", drift_snr: "Drift SNR",
    iv_r2: "1/v fit (quadratic)", iv_slope: "1/v slope (quadratic)", rain_30: "Rain, 30 d", accel: "Acceleration",
    iv_tf_days: "1/v zero-crossing", iv4_slope: "1/v slope (4-pass)", iv4_r2: "1/v fit (4-pass)",
    iv4_tf_days: "1/v zero-crossing (4-pass)", iv6_r2: "1/v fit (6-pass)", iv6_tf_days: "1/v zero-crossing (6-pass)",
    iv6_n: "1/v points (6-pass)", iv4_n: "1/v points (4-pass)", rain_14: "Rain, 14 d", wet_season: "Wet season",
  };
  const state = { siteId: null, locId: null, idx: 0, timer: null, playing: false, view: "replay" };
  const refs = { markers: {}, rows: {} };
  let riskChart = null, motionChart = null;
  let validationBuilt = false;

  const icon = (name) => `<svg class="icon" aria-hidden="true"><use href="#i-${name}"></use></svg>`;
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  const pct = (v) => (v == null || Number.isNaN(v) ? "—" : `${Math.round(v * 100)}%`);
  const pct1 = (v) => (v == null || Number.isNaN(v) ? "—" : `${(v * 100).toFixed(1)}%`);
  const html = (v) => (v == null || Number.isNaN(v) ? "—" : `${Math.round(v * 100)}<small>%</small>`);
  const fmtDate = (iso, short = false) => {
    if (!iso) return "—";
    const d = new Date(`${iso}T00:00:00`);
    if (Number.isNaN(d.getTime())) return "—";
    return d.toLocaleDateString("en-GB", short ? { day: "numeric", month: "short" } : { day: "numeric", month: "short", year: "numeric" });
  };
  const addDays = (iso, days) => {
    const d = new Date(`${iso}T00:00:00`);
    d.setDate(d.getDate() + Math.round(days));
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  };
  const tickDate = (iso) => {
    const d = new Date(`${iso}T00:00:00`);
    return Number.isNaN(d.getTime()) ? iso : `${d.toLocaleDateString("en-GB", { month: "short" })} '${String(d.getFullYear()).slice(-2)}`;
  };
  const levelLabel = (lv) => LEVEL_LABEL[lv] || "No call";
  const site = () => D.sites[state.siteId];

  /* ---------------- charts ---------------- */

  function chartSetup() {
    if (!window.Chart) return;
    Chart.defaults.font.family = SANS;
    Chart.defaults.font.size = 11;
    Chart.defaults.color = C.muted;
    Chart.defaults.animation = false;
    Chart.defaults.plugins.legend.display = false;
    Chart.defaults.plugins.tooltip.backgroundColor = "#ffffff";
    Chart.defaults.plugins.tooltip.borderColor = C.axis;
    Chart.defaults.plugins.tooltip.borderWidth = 1;
    Chart.defaults.plugins.tooltip.titleColor = C.ink;
    Chart.defaults.plugins.tooltip.bodyColor = C.ink2;
    Chart.defaults.plugins.tooltip.padding = 10;
    Chart.defaults.plugins.tooltip.cornerRadius = 4;
    Chart.defaults.plugins.tooltip.displayColors = false;
    Chart.register({
      id: "cwChrome",
      afterDatasetsDraw(chart) {
        const o = chart.$chrome;
        if (!o) return;
        const { ctx, chartArea, scales } = chart;
        ctx.save();
        if (o.thresholds) {
          const rows = o.thresholds
            .map((t) => Object.assign({}, t, { y: scales.y.getPixelForValue(t.value) }))
            .filter((t) => t.y >= chartArea.top && t.y <= chartArea.bottom)
            .sort((a, b) => a.y - b.y);
          let lastLabelY = -Infinity;
          for (const t of rows) {
            ctx.strokeStyle = t.color;
            ctx.lineWidth = 1;
            ctx.setLineDash([4, 4]);
            ctx.beginPath();
            ctx.moveTo(chartArea.left, t.y);
            ctx.lineTo(chartArea.right, t.y);
            ctx.stroke();
            ctx.setLineDash([]);
            const text = `${t.label} ${t.value.toFixed(2)}`;
            ctx.font = `500 9px ${MONO}`;
            const w = ctx.measureText(text).width;
            const ty = Math.max(t.y, lastLabelY + 14);
            lastLabelY = ty;
            ctx.fillStyle = "rgba(255,255,255,.9)";
            ctx.fillRect(chartArea.left + 1, ty - 7, w + 6, 13);
            ctx.fillStyle = t.text;
            ctx.textAlign = "left";
            ctx.textBaseline = "middle";
            ctx.fillText(text, chartArea.left + 4, ty - 0.5);
          }
        }
        if (o.eventIndex != null) {
          const x = scales.x.getPixelForValue(o.eventIndex, o.eventIndex);
          if (Number.isFinite(x) && x >= chartArea.left - 1 && x <= chartArea.right + 1) {
            ctx.strokeStyle = "rgba(177,56,50,.75)";
            ctx.lineWidth = 1.2;
            ctx.setLineDash([5, 4]);
            ctx.beginPath();
            ctx.moveTo(x, chartArea.top);
            ctx.lineTo(x, chartArea.bottom);
            ctx.stroke();
            ctx.setLineDash([]);
            ctx.fillStyle = C.critical;
            ctx.font = `600 10px ${SANS}`;
            ctx.textAlign = "right";
            ctx.textBaseline = "top";
            ctx.fillText(o.eventLabel, x - 6, chartArea.top + 4);
          }
        }
        ctx.restore();
      },
    });
  }

  const xScale = (extra = {}) => Object.assign({
    grid: { display: false },
    border: { display: true, color: C.axis },
    ticks: {
      color: C.muted, maxTicksLimit: 7, maxRotation: 0, autoSkip: true, padding: 6,
      font: { family: MONO, size: 10 },
      callback(value) { return tickDate(this.getLabelForValue(value)); },
    },
  }, extra);

  const yScale = (extra = {}) => Object.assign({
    grid: { color: (ctx) => (ctx.tick && ctx.tick.value === 0 ? C.zero : C.grid), drawTicks: false },
    border: { display: false },
    ticks: { color: C.muted, padding: 8, font: { family: MONO, size: 10 } },
  }, extra);

  function makeRiskChart() {
    if (riskChart) return riskChart;
    const ctx = $("riskChart").getContext("2d");
    riskChart = new Chart(ctx, {
      type: "line",
      data: { labels: [], datasets: [
        { label: "Upper 90%", data: [], borderWidth: 0, pointRadius: 0, pointHitRadius: 0, fill: false, tension: 0.16 },
        { label: "Lower 10%", data: [], borderWidth: 0, pointRadius: 0, pointHitRadius: 0, fill: "-1", backgroundColor: C.band, tension: 0.16 },
        { label: "Risk score", data: [], borderColor: C.brand2, borderWidth: 2, pointRadius: [], pointHoverRadius: 4, pointBackgroundColor: "#ffffff", pointBorderColor: C.brand2, pointBorderWidth: 1.3, pointHitRadius: 10, fill: false, tension: 0.16, spanGaps: false },
      ] },
      options: {
        responsive: true, maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        scales: {
          x: xScale(),
          y: yScale({ min: 0, max: 1, ticks: { stepSize: 0.25, color: C.muted, padding: 8, font: { family: MONO, size: 10 }, callback: (v) => `${Math.round(v * 100)}%` } }),
        },
        plugins: { tooltip: {
          filter: (item) => item.datasetIndex === 2,
          callbacks: {
            title: (items) => fmtDate(riskChart.data.labels[items[0].dataIndex]),
            label: (item) => `Risk score  ${pct(item.parsed.y)}`,
          },
        } },
      },
    });
    return riskChart;
  }

  function makeMotionChart() {
    if (motionChart) return motionChart;
    const ctx = $("motionChart").getContext("2d");
    motionChart = new Chart(ctx, {
      type: "line",
      data: { labels: [], datasets: [
        { label: "Upper SE", data: [], borderWidth: 0, pointRadius: 0, pointHitRadius: 0, fill: false, tension: 0.14 },
        { label: "Lower SE", data: [], borderWidth: 0, pointRadius: 0, pointHitRadius: 0, fill: "-1", backgroundColor: "rgba(28,86,110,.10)", tension: 0.14 },
        { label: "Displacement", data: [], borderColor: C.brand2, borderWidth: 2, pointRadius: [], pointHoverRadius: 4, pointBackgroundColor: "#ffffff", pointBorderColor: C.brand2, pointBorderWidth: 1.3, pointHitRadius: 10, fill: false, tension: 0.12, spanGaps: false },
      ] },
      options: {
        responsive: true, maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        scales: {
          x: xScale(),
          y: yScale({ ticks: { color: C.muted, padding: 8, maxTicksLimit: 6, font: { family: MONO, size: 10 }, callback: (v) => Number(v).toFixed(0) } }),
        },
        plugins: { tooltip: {
          filter: (item) => item.datasetIndex === 2,
          callbacks: {
            title: (items) => fmtDate(motionChart.data.labels[items[0].dataIndex]),
            label: (item) => `Displacement  ${Number(item.parsed.y).toFixed(2)} mm`,
          },
        } },
      },
    });
    return motionChart;
  }

  /* ---------------- replay ---------------- */

  function buildPointsUI() {
    const s = site();
    $("pointLayer").innerHTML = "";
    $("pointsBody").innerHTML = "";
    refs.markers = {};
    refs.rows = {};
    for (const loc of s.locations) {
      const pin = document.createElement("button");
      pin.type = "button";
      pin.className = "point-pin";
      pin.style.left = `${loc.x * 100}%`;
      pin.style.top = `${loc.y * 100}%`;
      pin.textContent = loc.id;
      pin.addEventListener("click", () => selectPoint(loc.id));
      $("pointLayer").appendChild(pin);
      refs.markers[loc.id] = pin;

      const tr = document.createElement("tr");
      tr.tabIndex = 0;
      tr.dataset.id = loc.id;
      tr.innerHTML = `<td class="pt">${loc.id}</td><td><span class="pt-name">${loc.name}</span><span class="pt-role">${loc.track || loc.role}</span></td><td class="num"><span class="row-score">—</span><span class="row-status"><i></i><span>—</span></span></td>`;
      tr.addEventListener("click", () => selectPoint(loc.id));
      tr.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); selectPoint(loc.id); } });
      $("pointsBody").appendChild(tr);
      refs.rows[loc.id] = tr;
    }
  }

  function selectPoint(id) {
    if (!site().locations.some((l) => l.id === id)) return;
    state.locId = id;
    render();
  }

  function topPointAt(rec, s) {
    let topId = null;
    for (const loc of s.locations) {
      const st = rec.points[loc.id];
      if (!st || !st.usable || st.p == null) continue;
      const cur = topId ? rec.points[topId] : null;
      if (!cur || RANK[st.level] > RANK[cur.level] || (RANK[st.level] === RANK[cur.level] && st.p > cur.p)) topId = loc.id;
    }
    return topId;
  }

  function renderDocHeader() {
    const s = site();
    $("projectName").textContent = s.name;
    $("docTitle").textContent = s.name;
    $("docSubtitle").textContent = s.id === "brumadinho"
      ? "Causal replay · Sentinel-1 InSAR + rainfall · trained on synthetic worlds, never on Brumadinho."
      : "External check · frozen model · no outcome labels in this window.";
    const br = D.sites.brumadinho;
    const lead = br.summary.first_confirmed_warning ? br.summary.locations[br.summary.first_confirmed_warning.point].lead_days : null;
    const auroc = D.benchmark.metrics.model.auroc.toFixed(3);
    const stats = s.id === "brumadinho"
      ? [["First confirmed warning", lead != null ? `${lead} days` : "—"], ["Synthetic AUROC", auroc], ["Evidence base", `${D.meta.pixel_observations.toLocaleString()} obs`]]
      : [["Outcome labels", "None"], ["Record window", "2017–2019"], ["Monitoring points", String(s.locations.length)]];
    $("docStats").innerHTML = stats.map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join("");
  }

  function selectSite(id) {
    pause();
    state.siteId = id;
    const s = site();
    state.idx = s.dates.length - 1;
    state.locId = topPointAt(s.replay[state.idx], s) || s.locations[0].id;
    qsa(".seg-btn").forEach((b) => {
      const on = b.dataset.site === id;
      b.classList.toggle("active", on);
      b.setAttribute("aria-pressed", on ? "true" : "false");
    });
    $("dateSlider").max = String(s.dates.length - 1);
    $("dateSlider").value = String(state.idx);
    $("replayNote").textContent = s.note;
    $("siteName").textContent = `${s.short} · ${s.locations.length} points`;
    renderDocHeader();
    buildPointsUI();
    render();
  }

  function pause() {
    if (state.timer) { clearInterval(state.timer); state.timer = null; }
    state.playing = false;
    setPlayButton();
  }

  function setPlayButton() {
    const btn = $("playBtn");
    if (!btn || !state.siteId) return;
    const last = site().dates.length - 1;
    if (state.playing) btn.innerHTML = `${icon("pause")}<span>Pause</span>`;
    else if (state.idx >= last) btn.innerHTML = `${icon("rotate-ccw")}<span>Replay</span>`;
    else btn.innerHTML = `${icon("play")}<span>Play</span>`;
  }

  function togglePlay() {
    const s = site();
    if (state.playing) { pause(); return; }
    if (state.idx >= s.dates.length - 1) {
      state.idx = 0;
      $("dateSlider").value = "0";
      render();
    }
    state.playing = true;
    setPlayButton();
    state.timer = setInterval(() => {
      if (state.idx >= s.dates.length - 1) { pause(); return; }
      state.idx += 1;
      $("dateSlider").value = String(state.idx);
      render();
    }, REDUCED ? 850 : 340);
  }

  function step(delta) {
    pause();
    state.idx = clamp(state.idx + delta, 0, site().dates.length - 1);
    $("dateSlider").value = String(state.idx);
    render();
  }

  function render() {
    const s = site();
    const rec = s.replay[state.idx];
    $("dateOut").textContent = fmtDate(rec.date);
    $("dateSlider").value = String(state.idx);
    setPlayButton();

    // Site-level alert follows the most advanced level first, then score.
    const topId = topPointAt(rec, s);
    const top = topId ? rec.points[topId] : null;
    const topLoc = topId ? s.locations.find((l) => l.id === topId) : null;
    const siteLv = top ? top.level : "no_call";
    const siteEl = $("siteStatus");
    siteEl.dataset.level = siteLv;
    siteEl.textContent = levelLabel(siteLv);
    $("siteRisk").innerHTML = top ? html(top.p) : "—";
    $("siteRiskPoint").textContent = top && topLoc
      ? `${topLoc.id} · range ${pct(top.p_lo)}–${pct(top.p_hi)}`
      : "No usable pass yet";

    // Point markers and table rows.
    for (const loc of s.locations) {
      const st = rec.points[loc.id];
      const lv = st && st.pass_date ? st.level : "no_call";
      const score = st && st.pass_date ? pct(st.p) : "—";
      const pin = refs.markers[loc.id];
      pin.dataset.level = lv;
      pin.classList.toggle("selected", loc.id === state.locId);
      pin.setAttribute("aria-label", `${loc.id}, ${loc.name}: ${levelLabel(lv)}, score ${score}`);
      pin.title = `${loc.name} · ${score} ${levelLabel(lv)}`;

      const row = refs.rows[loc.id];
      row.classList.toggle("selected", loc.id === state.locId);
      row.setAttribute("aria-label", `Select ${loc.id}, ${loc.name}`);
      row.querySelector(".row-score").textContent = score;
      const rs = row.querySelector(".row-status");
      rs.dataset.level = lv;
      rs.querySelector("span").textContent = levelLabel(lv);
    }

    // Selected point detail.
    const loc = s.locations.find((l) => l.id === state.locId);
    const st = rec.points[state.locId];
    $("pointEyebrow").textContent = `${loc.id} · ${loc.track || loc.role}`;
    $("pointName").textContent = loc.name;
    const pStatus = $("pointStatus");
    const plv = st && st.pass_date ? st.level : "no_call";
    pStatus.dataset.level = plv;
    pStatus.textContent = levelLabel(plv);
    const hasScore = st && st.usable && st.p != null;
    $("pointP").innerHTML = hasScore ? html(st.p) : "—";
    $("pointRange").textContent = hasScore ? `range ${pct(st.p_lo)}–${pct(st.p_hi)}` : "no usable score";
    $("pointMotion").textContent = st && st.motion != null ? `${st.motion >= 0 ? "+" : "−"}${Math.abs(st.motion).toFixed(1)} mm` : "—";
    $("pointAgree").textContent = st && st.pix_agree != null ? `${Math.round(st.pix_agree * 100)}%` : "—";
    $("pointPassDate").textContent = st && st.pass_date ? `pass ${fmtDate(st.pass_date)}` : "no pass yet";
    renderForecast(st);
    renderDrivers(st);
    updateCharts(rec, s);
    renderMilestones(rec, s);
    updateStatusBar();
  }

  function renderForecast(st) {
    const box = $("forecastBox");
    const main = $("forecastMain");
    const sub = $("forecastSub");
    if (!st || !st.pass_date) {
      box.dataset.state = "none";
      main.textContent = "No pass on or before this date";
      sub.textContent = "Select a later decision date.";
    } else if (!st.usable) {
      box.dataset.state = "none";
      main.textContent = "Insufficient recent data for a call";
      sub.textContent = "Needs at least 4 usable passes in 120 days with a stable pixel footprint.";
    } else if (st.forecast) {
      const f = st.forecast;
      const zero = addDays(st.pass_date, f.tf_days);
      const lo = addDays(st.pass_date, f.lo);
      const hi = addDays(st.pass_date, f.hi);
      box.dataset.state = f.tf_days <= 30 ? "near" : "valid";
      if (f.tf_days <= 0) {
        main.innerHTML = `Zero-crossing passed <b>${Math.abs(Math.round(f.tf_days))} d</b> before this pass`;
      } else {
        main.innerHTML = `Zero-crossing in <b>≈ ${Math.round(f.tf_days)} d</b> → ${fmtDate(zero)}`;
      }
      sub.textContent = `90% window ${fmtDate(lo, true)} – ${fmtDate(hi, true)} · R² ${f.r2.toFixed(2)} · n=${f.n} · ${f.method}`;
    } else {
      box.dataset.state = "none";
      main.textContent = "No credible inverse-velocity fit";
      sub.textContent = "Fit gate: n ≥ 4 · R² ≥ 0.35 · zero-crossing −30 to 180 d.";
    }
  }

  function driverRow(item, neutral) {
    const row = document.createElement("div");
    row.className = `driver${neutral ? " driver-neutral" : ""}`;
    const ico = document.createElement("span");
    ico.className = "driver-ico";
    ico.innerHTML = icon(item.icon || "info");
    const label = document.createElement("span");
    label.className = "driver-label";
    label.textContent = item.label;
    const detail = document.createElement("span");
    detail.className = "driver-detail";
    detail.textContent = item.detail;
    const prog = document.createElement("progress");
    prog.max = 100;
    prog.value = Math.round(clamp(item.strength, 0, 1) * 100);
    row.append(ico, label, detail, prog);
    return row;
  }

  function renderDrivers(st) {
    const wrap = $("drivers");
    wrap.innerHTML = "";
    if (!st || !st.usable) {
      wrap.appendChild(driverRow({ label: "No usable pass yet", detail: "waiting for recent data", strength: 0, icon: "info" }, true));
      return;
    }
    const list = (st.drivers || []).slice(0, 4);
    if (!list.length) {
      wrap.appendChild(driverRow({ label: "No strong precursor", detail: "below reference band", strength: 0, icon: "info" }, true));
      return;
    }
    for (const d of list) {
      wrap.appendChild(driverRow({ label: d.label, detail: d.detail, strength: d.strength, icon: DRIVER_ICONS[d.label] || "activity" }, d.strength < 0.08));
    }
  }

  function updateCharts(rec, s) {
    const series = (s.series[state.locId] || []).filter((p) => p.date <= rec.date);
    const event = Boolean(s.event_date);
    const labels = series.map((p) => p.date);
    if (event) labels.push(s.event_date);
    const eventIndex = event ? labels.length - 1 : null;
    const eventLabel = event ? `Collapse ${fmtDate(s.event_date, true)}` : null;
    const pad = (arr) => (event ? arr.concat([null]) : arr);

    const rc = makeRiskChart();
    const T = D.meta.thresholds;
    rc.data.labels = labels;
    rc.data.datasets[0].data = pad(series.map((p) => (p.usable && p.p_hi != null ? +p.p_hi.toFixed(3) : null)));
    rc.data.datasets[1].data = pad(series.map((p) => (p.usable && p.p_lo != null ? +p.p_lo.toFixed(3) : null)));
    rc.data.datasets[2].data = pad(series.map((p) => (p.usable && p.p != null ? +p.p.toFixed(3) : null)));
    rc.data.datasets[2].pointRadius = pad(series.map((p, i) => (p.usable && p.p != null ? (i === series.length - 1 ? 3.2 : 1.8) : 0)));
    rc.$chrome = {
      thresholds: [
        { label: "Critical", value: T.critical, color: "rgba(177,56,50,.55)", text: "#8f2b26" },
        { label: "Warning", value: T.warning, color: "rgba(189,87,26,.55)", text: "#93410f" },
        { label: "Watch", value: T.watch, color: "rgba(154,110,16,.6)", text: "#725109" },
      ],
      eventIndex, eventLabel,
    };
    rc.update("none");

    const mc = makeMotionChart();
    mc.data.labels = labels;
    mc.data.datasets[0].data = pad(series.map((p) => (p.motion == null || p.pix_se == null ? null : +(p.motion + p.pix_se).toFixed(2))));
    mc.data.datasets[1].data = pad(series.map((p) => (p.motion == null || p.pix_se == null ? null : +(p.motion - p.pix_se).toFixed(2))));
    mc.data.datasets[2].data = pad(series.map((p) => (p.motion == null ? null : +p.motion.toFixed(2))));
    mc.data.datasets[2].pointRadius = pad(series.map((p, i) => (p.motion == null ? 0 : (i === series.length - 1 ? 3.2 : 1.8))));
    mc.$chrome = { eventIndex, eventLabel };
    mc.update("none");
    $("motionLegend").textContent = `${state.locId} · ${s.motion_label} · mm`;
  }

  function renderMilestones(rec, s) {
    const sum = s.summary;
    const date = rec.date;
    const reached = (d) => Boolean(d && d <= date);
    const confirmed = [];
    for (const loc of s.locations) {
      const sm = sum.locations[loc.id] || {};
      if (sm.confirmed_warning && sm.confirmed_warning.date) {
        confirmed.push({ date: sm.confirmed_warning.date, point: loc.id, p: sm.confirmed_warning.p, lead: sm.lead_days });
      }
    }
    confirmed.sort((a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : b.p - a.p));

    const cards = [];
    if (sum.first_watch) {
      const on = reached(sum.first_watch.date);
      cards.push({
        label: "First watch", state: on ? "reached" : "future",
        value: on ? fmtDate(sum.first_watch.date) : "—",
        sub: on ? `${sum.first_watch.point} · score ${pct(sum.first_watch.p)}` : "Not yet reached",
      });
    }
    for (let i = 0; i < 2; i++) {
      const cw = confirmed[i];
      const label = i === 0 ? "Confirmed warning" : "Next confirmed warning";
      if (cw && reached(cw.date)) {
        cards.push({
          label, state: "reached", value: fmtDate(cw.date),
          sub: cw.lead != null ? `${cw.point} · ${cw.lead} days before collapse` : `${cw.point} · two consecutive passes`,
        });
      } else {
        cards.push({ label, state: "future", value: "—", sub: "Not yet" });
      }
    }
    if (s.event_date) {
      const days = Math.round((new Date(`${s.event_date}T00:00:00`) - new Date(`${date}T00:00:00`)) / 86400000);
      cards.push({ label: "Collapse", state: "collapse", value: fmtDate(s.event_date), sub: days > 0 ? `${days} days after this pass` : "Event date" });
    } else {
      const on = date >= s.dates[s.dates.length - 1];
      cards.push({ label: "Record ends", state: on ? "reached" : "future", value: fmtDate(s.dates[s.dates.length - 1]), sub: "No labelled failure" });
    }
    $("milestones").innerHTML = cards.map((c) => `<div class="milestone ${c.state}"><span class="ms-label"><i></i>${c.label}</span><span class="ms-value">${c.value}</span><span class="ms-sub">${c.sub}</span></div>`).join("");
  }

  /* ---------------- validation ---------------- */

  function buildLeadTable() {
    const s = D.sites[D.meta.primary_site];
    const body = s.locations.map((loc) => {
      const sm = s.summary.locations[loc.id] || {};
      const first = sm.first_warning && sm.first_warning.date ? fmtDate(sm.first_warning.date, true) : null;
      const conf = sm.confirmed_warning && sm.confirmed_warning.date ? fmtDate(sm.confirmed_warning.date, true) : null;
      const lead = sm.lead_days;
      const peak = sm.peak_level || "no_call";
      const peakP = sm.peak_p != null ? sm.peak_p.toFixed(2) : "";
      const leadCell = lead == null
        ? `<span class="muted">—</span><span class="cell-sub">not confirmed</span>`
        : `<span class="lead-value">${lead} d</span><span class="cell-sub">before collapse</span>`;
      const firstCell = first ? `<span class="mono">${first}</span>` : `<span class="muted">—</span>`;
      const confCell = conf ? `<span class="mono">${conf}</span>` : `<span class="muted">—</span>`;
      return `<tr>
        <td class="pt">${loc.id}</td>
        <td><span class="pt-name">${loc.name}</span><span class="pt-role">${loc.track || loc.role}</span></td>
        <td class="col-opt">${firstCell}</td>
        <td>${confCell}</td>
        <td>${leadCell}</td>
        <td><span class="st" data-level="${peak}">${levelLabel(peak)}</span><span class="cell-sub">${peakP}</span></td>
      </tr>`;
    }).join("");
    $("leadBody").innerHTML = body;
  }

  function buildBenchmark() {
    const b = D.benchmark;
    const rows = [
      { key: "physics", name: "Inverse-velocity rule", sub: "1/v zero-crossing · no learning", m: b.metrics.physics },
      { key: "logistic", name: "Logistic regression", sub: "same features · calibrated", m: b.metrics.logistic },
      { key: "model", name: "CreepWatch ensemble", sub: "five gradient-boosted members · calibrated", m: b.metrics.model, main: true },
    ];
    const best = {};
    for (const k of ["auroc", "ap", "brier", "ece"]) {
      const lower = k === "brier" || k === "ece";
      let v = null;
      for (const r of rows) {
        const x = r.m[k];
        if (x == null) continue;
        if (v == null || (lower ? x < v : x > v)) v = x;
      }
      best[k] = v;
    }
    const cell = (r, k, digits) => {
      const x = r.m[k];
      if (x == null) return `<span class="bench-val">—</span>`;
      const isBest = best[k] != null && Math.abs(x - best[k]) < 1e-12;
      return `<span class="bench-val${isBest ? " best" : ""}">${x.toFixed(digits)}</span>`;
    };
    $("benchTable").innerHTML = `<div class="bench-table">
      <div class="bench-head"><span>Method</span><span>AUROC</span><span>AP</span><span>Brier</span><span>ECE</span></div>
      ${rows.map((r) => `<div class="bench-row${r.main ? " main" : ""}"><div class="bench-name">${r.name}<span class="bench-sub">${r.sub}</span></div>${cell(r, "auroc", 3)}${cell(r, "ap", 3)}${cell(r, "brier", 3)}${cell(r, "ece", 3)}</div>`).join("")}
    </div>`;
    $("benchRows").textContent = `${b.test.n_rows.toLocaleString()} rows · ${b.test.n_fail_scenarios} failure / ${b.test.n_benign_scenarios} benign test worlds · ${pct(b.test.prevalence)} positive rows`;

    const ev = b.events;
    const lead = ev.median_lead_days == null ? "—" : `${ev.median_lead_days} d`;
    const metrics = [
      { value: pct1(ev.failure_sustained_recall), label: "Confirmed warning recall", sub: "failure worlds" },
      { value: pct1(ev.benign_sustained_rate), label: "Confirmed false warnings", sub: "benign worlds" },
      { value: lead, label: "Median lead time", sub: "when a warning confirmed" },
      { value: pct1(ev.failure_any_recall), label: "Any Warning pass", sub: "single-pass recall" },
    ];
    $("eventStats").innerHTML = metrics.map((m) => `<div class="metric"><strong>${m.value}</strong><span>${m.label}</span><small>${m.sub}</small></div>`).join("");

    if (window.Chart) {
      const ctxt = $("calChart").getContext("2d");
      const cal = b.calibration;
      const calChart = new Chart(ctxt, {
        type: "scatter",
        data: { datasets: [
          { label: "Calibration", data: cal.pred.map((p, i) => ({ x: p, y: cal.observed[i] })), showLine: true, borderColor: C.brand2, backgroundColor: C.brand2, borderWidth: 2, pointRadius: 3, pointHoverRadius: 4, tension: 0.2 },
          { label: "Perfect", data: [{ x: 0, y: 0 }, { x: 1, y: 1 }], showLine: true, borderColor: "#aeb9be", borderDash: [4, 4], borderWidth: 1, pointRadius: 0 },
        ] },
        options: {
          responsive: true, maintainAspectRatio: false,
          scales: {
            x: { min: 0, max: 1, grid: { color: C.grid }, border: { display: true, color: C.axis }, ticks: { stepSize: 0.25, color: C.muted, font: { family: MONO, size: 9 }, callback: (v) => `${Math.round(v * 100)}%` }, title: { display: true, text: "Predicted risk", color: C.faint, font: { family: SANS, size: 10, weight: "500" } } },
            y: { min: 0, max: 1, grid: { color: C.grid }, border: { display: false }, ticks: { stepSize: 0.25, color: C.muted, font: { family: MONO, size: 9 }, callback: (v) => `${Math.round(v * 100)}%` }, title: { display: true, text: "Observed frequency", color: C.faint, font: { family: SANS, size: 10, weight: "500" } } },
          },
          plugins: { tooltip: { callbacks: { label: (item) => item.datasetIndex === 0 ? `Predicted ${pct(item.parsed.x)} · observed ${pct(item.parsed.y)}` : "Perfect calibration" } } },
        },
      });
      window.__calChart = calChart;

      const imp = (b.importance || []).slice(0, 9);
      const ictx = $("importanceChart").getContext("2d");
      const importanceChart = new Chart(ictx, {
        type: "bar",
        data: { labels: imp.map((x) => SHORT_FEATURES[x.feature] || x.label || x.feature), datasets: [{ data: imp.map((x) => +x.drop.toFixed(3)), backgroundColor: C.brand, hoverBackgroundColor: C.brand2, barThickness: 11, borderRadius: 0 }] },
        options: {
          indexAxis: "y", responsive: true, maintainAspectRatio: false,
          scales: {
            x: { beginAtZero: true, grid: { color: C.grid, drawTicks: false }, border: { display: false }, ticks: { color: C.muted, maxTicksLimit: 5, font: { family: MONO, size: 9 }, callback: (v) => Number(v).toFixed(2) }, title: { display: true, text: "Drop in average precision", color: C.faint, font: { family: SANS, size: 10, weight: "500" } } },
            y: { grid: { display: false }, border: { display: false }, ticks: { color: C.ink2, font: { family: SANS, size: 11 }, padding: 4 } },
          },
          plugins: { tooltip: { callbacks: { label: (item) => `Importance  ${Number(item.parsed.x).toFixed(3)}` } } },
        },
      });
      window.__importanceChart = importanceChart;
    }
  }

  function buildExternal() {
    const s = D.sites.sul_superior;
    const lastRec = s.replay[s.replay.length - 1];
    $("sulBody").innerHTML = s.locations.map((loc) => {
      const st = lastRec.points[loc.id];
      const sm = s.summary.locations[loc.id] || {};
      const latestLv = st && st.level ? st.level : "no_call";
      const peakLv = sm.peak_level || "no_call";
      const first = sm.first_warning && sm.first_warning.date ? fmtDate(sm.first_warning.date, true) : null;
      return `<tr>
        <td><span class="pt-name">${loc.id} · ${loc.name}</span><span class="pt-role">${loc.role || ""}</span></td>
        <td class="sul-opt"><span class="mono">${st && st.pass_date ? fmtDate(st.pass_date, true) : "—"}</span></td>
        <td><span class="st" data-level="${latestLv}">${levelLabel(latestLv)}</span><span class="cell-sub">${pct(st && st.p)}</span></td>
        <td><span class="st" data-level="${peakLv}">${levelLabel(peakLv)}</span><span class="cell-sub">${sm.peak_p != null ? sm.peak_p.toFixed(2) + " · " + fmtDate(sm.peak_date, true) : "—"}</span></td>
        <td class="sul-opt">${first ? `<span class="mono">${first}</span>` : `<span class="muted">—</span>`}</td>
      </tr>`;
    }).join("");
  }

  function buildPolicy() {
    const T = D.meta.thresholds;
    $("polWatch").textContent = T.watch.toFixed(2);
    $("polWarning").textContent = T.warning.toFixed(2);
    $("polCritical").textContent = T.critical.toFixed(2);
  }

  /* ---------------- app shell ---------------- */

  function ensureValidation() {
    if (validationBuilt) return;
    validationBuilt = true;
    buildLeadTable();
    buildBenchmark();
    buildExternal();
  }

  function updateStatusBar() {
    const T = D.meta.thresholds;
    $("sbThresholds").textContent = `${T.watch.toFixed(2)} / ${T.warning.toFixed(2)} / ${T.critical.toFixed(2)}`;
    const dot = $("statusDot");
    const left = $("statusLeft");
    if (state.view === "replay" && state.siteId) {
      const s = site();
      const rec = s.replay[state.idx];
      const topId = topPointAt(rec, s);
      const st = topId ? rec.points[topId] : null;
      dot.dataset.level = st ? st.level : "no_call";
      left.textContent = st
        ? `${s.name} · ${fmtDate(rec.date)} · ${topId} ${levelLabel(st.level)} ${pct(st.p)}`
        : `${s.name} · ${fmtDate(rec.date)} · no usable pass`;
    } else if (state.view === "validation") {
      dot.dataset.level = "brand";
      left.textContent = "Validation · Brumadinho held-out case study + synthetic test worlds";
    } else {
      dot.dataset.level = "brand";
      left.textContent = "Method & limits · alert policy, inverse-velocity anchor, limitations";
    }
  }

  function setView(name, opts = {}) {
    if (!["replay", "validation", "method"].includes(name)) name = "replay";
    state.view = name;
    qsa(".tab-btn").forEach((b) => {
      const on = b.dataset.view === name;
      b.classList.toggle("active", on);
      b.setAttribute("aria-selected", on ? "true" : "false");
    });
    qsa(".view").forEach((v) => { v.hidden = v.id !== `view-${name}`; });
    if (name === "validation") ensureValidation();
    updateStatusBar();
    if (!opts.keepScroll) window.scrollTo({ top: 0, behavior: "auto" });
    requestAnimationFrame(() => {
      if (name === "replay") {
        try { if (riskChart) riskChart.resize(); if (motionChart) motionChart.resize(); } catch (e) { /* noop */ }
      }
      if (name === "validation") {
        try { if (window.__calChart) window.__calChart.resize(); if (window.__importanceChart) window.__importanceChart.resize(); } catch (e) { /* noop */ }
      }
    });
  }

  function init() {
    chartSetup();
    buildPolicy();

    qsa(".tab-btn").forEach((b) => b.addEventListener("click", () => {
      setView(b.dataset.view);
      history.replaceState(null, "", `${window.location.pathname}${window.location.search}#${b.dataset.view}`);
    }));
    qsa(".seg-btn").forEach((b) => b.addEventListener("click", () => selectSite(b.dataset.site)));
    $("playBtn").addEventListener("click", togglePlay);
    $("prevBtn").addEventListener("click", () => step(-1));
    $("nextBtn").addEventListener("click", () => step(1));
    $("latestBtn").addEventListener("click", () => { pause(); state.idx = site().dates.length - 1; render(); });
    $("dateSlider").addEventListener("input", (e) => {
      pause();
      state.idx = clamp(Number(e.target.value), 0, site().dates.length - 1);
      render();
    });
    $("openSulBtn").addEventListener("click", () => {
      selectSite("sul_superior");
      setView("replay");
    });
    document.addEventListener("keydown", (e) => {
      if (e.code === "Space" && document.activeElement === document.body && state.view === "replay") { e.preventDefault(); togglePlay(); }
    });

    const params = new URLSearchParams(window.location.search);
    const hash = window.location.hash.replace(/^#/, "");
    let view = params.get("view");
    if (!view) view = hash === "validation" || hash === "backtest" ? "validation" : hash === "method" ? "method" : "replay";
    const wantedSite = params.get("site");
    selectSite(wantedSite && D.sites[wantedSite] ? wantedSite : D.meta.primary_site);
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
    setView(view, { keepScroll: true });
  }

  init();
})();
