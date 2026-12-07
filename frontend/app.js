const LAHORE_HUBS = [
  { id: "HUB-LHR-01", name: "DHA Phase 5 Hub", lat: 31.4697, lon: 74.4090 },
  { id: "HUB-LHR-02", name: "Gulberg III Hub", lat: 31.5112, lon: 74.3425 },
  { id: "HUB-LHR-03", name: "Johar Town Hub", lat: 31.4673, lon: 74.2659 },
  { id: "HUB-LHR-04", name: "Model Town Hub", lat: 31.4835, lon: 74.3274 },
  { id: "HUB-LHR-05", name: "Bahria Town Hub", lat: 31.3688, lon: 74.1806 },
  { id: "HUB-LHR-06", name: "Cantt Cavalry Hub", lat: 31.5190, lon: 74.3780 },
  { id: "HUB-LHR-07", name: "Allama Iqbal Town Hub", lat: 31.5126, lon: 74.2836 },
  { id: "HUB-LHR-08", name: "Walled City Hub", lat: 31.5820, lon: 74.3145 },
  { id: "HUB-LHR-09", name: "Township Hub", lat: 31.4545, lon: 74.3025 },
  { id: "HUB-LHR-10", name: "Shahdara Hub", lat: 31.6175, lon: 74.2940 },
  { id: "HUB-LHR-11", name: "Shadman Hub", lat: 31.5390, lon: 74.3310 },
  { id: "HUB-LHR-12", name: "Sabzazar Hub", lat: 31.5150, lon: 74.2540 },
];

const VIEW_TITLES = {
  overview: "Dispatch Overview",
  maps: "H3 Spatial Maps",
  routing: "Route Engine",
  addresses: "Address Intelligence",
  models: "ML & Forecasting (Day 2)",
  vrp: "VRP & Dispatch Optimization (Day 3)",
  simrl: "Digital Twin & RL Dispatch (Day 4)",
  agents: "UrduLish Agent & Ops Copilot (Day 4)",
  liveops: "Live Operations Map, Rider & Customer Tracking (Day 5)",
  impact: "CEO Impact Evaluation, A/B Design & Live Demo (Day 5)",
};

let routeMap = null;
let routeLayer = null;
let liveOpsMap = null;
let liveOpsLayer = null;
const chartRegistry = {};

function renderChart(id, config) {
  if (chartRegistry[id]) chartRegistry[id].destroy();
  const canvas = document.getElementById(id);
  if (!canvas || typeof Chart === "undefined") return;
  chartRegistry[id] = new Chart(canvas, config);
}

function chartGridColors() {
  const dark = document.documentElement.getAttribute("data-theme") === "dark";
  return {
    tick: dark ? "#9b9f96" : "#5a5e58",
    grid: dark ? "rgba(255,255,255,0.08)" : "rgba(0,0,0,0.07)",
    ink: dark ? "#ece9e1" : "#181a18",
  };
}

function switchView(viewId) {
  document.querySelectorAll(".nav-item").forEach((b) => {
    b.classList.toggle("active", b.dataset.view === viewId);
  });
  document.querySelectorAll(".view").forEach((v) => {
    v.classList.toggle("active", v.id === `view-${viewId}`);
  });
  document.getElementById("view-title").textContent = VIEW_TITLES[viewId] || viewId;
  if (viewId === "routing") {
    initRouteMap();
  }
  if (viewId === "liveops") {
    initLiveOpsMap();
    refreshRealtimeState();
  }
}

document.querySelectorAll(".nav-item").forEach((btn) => {
  btn.addEventListener("click", () => switchView(btn.dataset.view));
});

document.addEventListener("keydown", (e) => {
  if (e.target.tagName === "INPUT" || e.target.tagName === "SELECT") return;
  const keys = { "1": "overview", "2": "maps", "3": "routing", "4": "addresses", "5": "models", "6": "vrp", "7": "simrl", "8": "agents", "9": "liveops", "0": "impact" };
  if (keys[e.key]) switchView(keys[e.key]);
});

document.getElementById("theme-toggle").addEventListener("click", () => {
  const root = document.documentElement;
  const next = root.getAttribute("data-theme") === "light" ? "dark" : "light";
  root.setAttribute("data-theme", next);
  document.getElementById("theme-toggle").textContent =
    next === "light" ? "Switch to Night Shift" : "Switch to Daylight";
});

document.getElementById("map-select").addEventListener("change", (e) => {
  document.getElementById("h3-iframe").src = e.target.value;
});

async function loadHealth() {
  try {
    const r = await fetch("/health");
    const h = await r.json();
    const dbDot = document.getElementById("db-dot");
    dbDot.classList.add(h.database_connected ? "ok" : "bad");
    document.getElementById("db-status-text").textContent = h.database_connected
      ? "Supabase PostGIS: Live"
      : "PostGIS: Offline";

    const rtDot = document.getElementById("route-dot");
    rtDot.classList.add("ok");
    document.getElementById("route-status-text").textContent = `Routing: ${h.routing_backend}`;
  } catch {
    document.getElementById("db-status-text").textContent = "API unreachable";
  }
}

async function loadOverview() {
  const [ordRes, perfRes, ridRes, hotRes, seriesRes] = await Promise.all([
    fetch("/analytics/orders").then((r) => r.json()),
    fetch("/analytics/delivery-performance").then((r) => r.json()),
    fetch("/analytics/rider-utilisation").then((r) => r.json()),
    fetch("/analytics/hotspots?min_orders=30").then((r) => r.json()),
    fetch("/analytics/series").then((r) => r.json()),
  ]);

  const ord = ordRes.data;
  const perf = perfRes.data;
  const rid = ridRes.data;
  const series = seriesRes.data;
  const c = chartGridColors();

  renderChart("chart-daily", {
    type: "line",
    data: {
      labels: series.daily.map((d) => d.date.slice(5)),
      datasets: [{
        label: "Orders",
        data: series.daily.map((d) => d.orders),
        borderColor: "#181a18",
        backgroundColor: "rgba(24,26,24,0.08)",
        borderWidth: 2,
        pointRadius: 1.5,
        fill: true,
        tension: 0.2,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { ticks: { color: c.tick, maxTicksLimit: 10 }, grid: { display: false } },
        y: { ticks: { color: c.tick }, grid: { color: c.grid } },
      },
    },
  });

  renderChart("chart-hourly", {
    type: "bar",
    data: {
      labels: series.hourly.map((h) => `${String(h.hour).padStart(2, "0")}:00`),
      datasets: [{
        label: "Orders",
        data: series.hourly.map((h) => h.orders),
        backgroundColor: series.hourly.map((h) =>
          (h.hour >= 18 && h.hour <= 22) || (h.hour >= 11 && h.hour <= 14) ? "#c8431d" : "#5a5e58"
        ),
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { ticks: { color: c.tick, maxTicksLimit: 12 }, grid: { display: false } },
        y: { ticks: { color: c.tick }, grid: { color: c.grid } },
      },
    },
  });

  renderChart("chart-area-dur", {
    type: "bar",
    data: {
      labels: perf.by_area.map((a) => a.area_name),
      datasets: [
        { label: "Mean (m)", data: perf.by_area.map((a) => a.avg_duration_min), backgroundColor: "#181a18" },
        { label: "P90 (m)", data: perf.by_area.map((a) => a.p90_duration_min), backgroundColor: "#c8431d" },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        x: { ticks: { color: c.tick }, grid: { display: false } },
        y: { ticks: { color: c.tick }, grid: { color: c.grid } },
      },
    },
  });

  renderChart("chart-cod-seg", {
    type: "bar",
    data: {
      labels: perf.cod_by_segment.map((s) => s.customer_segment),
      datasets: [{
        label: "Refusal %",
        data: perf.cod_by_segment.map((s) => s.refusal_rate_pct),
        backgroundColor: ["#b86b11", "#c8431d", "#1e6b43", "#5a5e58"],
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { ticks: { color: c.tick }, grid: { display: false } },
        y: { ticks: { color: c.tick }, grid: { color: c.grid } },
      },
    },
  });

  document.getElementById("kpi-orders").textContent = ord.total_orders.toLocaleString();
  document.getElementById("kpi-peak").textContent = `Peak hour: ${String(ord.peak_hour_pkt).padStart(2, "0")}:00 PKT`;
  document.getElementById("kpi-mean-dur").textContent = `${perf.mean_duration_min} min`;
  document.getElementById("kpi-p90-dur").textContent = `P90: ${perf.p90_duration_min} min · Median: ${perf.median_duration_min} min`;
  document.getElementById("kpi-late").textContent = `${perf.overall_late_pct}%`;
  document.getElementById("kpi-cod").textContent = `${perf.overall_cod_refusal_pct}%`;
  document.getElementById("kpi-util").textContent = `Fleet utilisation: ${rid.mean_utilisation_pct}%`;

  const hubBody = document.querySelector("#hub-table tbody");
  hubBody.innerHTML = ord.hub_distribution
    .map(
      (h) => `<tr>
        <td>${h.hub_name}</td>
        <td>${h.area_name}</td>
        <td class="num">${h.order_id.toLocaleString()}</td>
        <td class="num">${((100 * h.order_id) / ord.total_orders).toFixed(1)}%</td>
      </tr>`
    )
    .join("");

  const areaBody = document.querySelector("#area-table tbody");
  areaBody.innerHTML = perf.by_area
    .map(
      (a) => `<tr>
        <td>${a.area_name}</td>
        <td class="num">${a.avg_duration_min}</td>
        <td class="num">${a.p90_duration_min}</td>
        <td class="num" style="color:${a.late_pct > 12 ? "var(--bad)" : "inherit"}">${a.late_pct}%</td>
      </tr>`
    )
    .join("");

  const hotBody = document.querySelector("#hotspot-table tbody");
  hotBody.innerHTML = (hotRes.data.late_delivery_hotspots || [])
    .slice(0, 12)
    .map(
      (c) => `<tr>
        <td class="mono">${c.h3_index}</td>
        <td class="num">${c.orders_count.toLocaleString()}</td>
        <td class="num">${c.avg_delivery_min}</td>
        <td class="num" style="color:var(--bad)">${(c.late_rate * 100).toFixed(1)}%</td>
        <td class="num">${(c.cod_refusal_rate * 100).toFixed(1)}%</td>
        <td class="num">${c.supply_demand_ratio}</td>
      </tr>`
    )
    .join("");
}

function populateHubSelects() {
  const orig = document.getElementById("orig-hub");
  const dest = document.getElementById("dest-hub");
  LAHORE_HUBS.forEach((h, idx) => {
    orig.add(new Option(`${h.name} (${h.id})`, idx));
    dest.add(new Option(`${h.name} (${h.id})`, idx));
  });
  orig.value = "1"; // Gulberg III
  dest.value = "0"; // DHA Phase 5
}

function initRouteMap() {
  if (!routeMap) {
    routeMap = L.map("leaflet-route-map").setView([31.505, 74.345], 12);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
    }).addTo(routeMap);
  }
  setTimeout(() => routeMap.invalidateSize(), 100);
}

document.getElementById("run-route-btn").addEventListener("click", async () => {
  const o = LAHORE_HUBS[Number(document.getElementById("orig-hub").value)];
  const d = LAHORE_HUBS[Number(document.getElementById("dest-hub").value)];
  document.getElementById("rt-dist").textContent = "Routing...";
  const res = await fetch(
    `/routing/route?orig_lat=${o.lat}&orig_lon=${o.lon}&dest_lat=${d.lat}&dest_lon=${d.lon}`
  ).then((r) => r.json());

  document.getElementById("rt-dist").textContent = `${res.distance_km} km`;
  document.getElementById("rt-dur").textContent = `${res.duration_min} min`;
  document.getElementById("rt-backend").textContent = res.backend;
  document.getElementById("rt-cached").textContent = res.cached ? "Yes" : "No";

  initRouteMap();
  if (routeLayer) routeMap.removeLayer(routeLayer);
  routeLayer = L.polyline(res.geometry, { color: "#c8431d", weight: 4 }).addTo(routeMap);
  routeMap.fitBounds(routeLayer.getBounds(), { padding: [30, 30] });
});

async function resolveAddress(addr) {
  document.getElementById("addr-result").textContent = "Resolving...";
  const res = await fetch("/addresses/geocode", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ address: addr }),
  }).then((r) => r.json());
  document.getElementById("addr-result").textContent = JSON.stringify(res, null, 2);
}

document.getElementById("resolve-addr-btn").addEventListener("click", () => {
  resolveAddress(document.getElementById("addr-input").value);
});

document.querySelectorAll(".chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    document.getElementById("addr-input").value = chip.dataset.addr;
    resolveAddress(chip.dataset.addr);
  });
});

async function loadBenchmarkAndDay2() {
  const [benchRes, d2Res] = await Promise.all([
    fetch("/analytics/address-benchmark").then((r) => r.json()),
    fetch("/analytics/day2").then((r) => r.json()),
  ]);

  const b = benchRes.data;
  document.getElementById("bench-summary").textContent =
    `Resolved ${b.successful_geocoding_pct}% · <=100m ${b.within_100m_accuracy_pct}% · Median ${b.median_positional_error_m}m`;
  document.querySelector("#bench-table tbody").innerHTML = b.by_category
    .map(
      (c) => `<tr>
        <td>${c.category}</td>
        <td class="num">${c.resolved}/${c.total}</td>
        <td class="num">${c.within_100m_pct}%</td>
        <td class="num">${c.median_error_m ?? "—"}</td>
        <td class="num">${c.mean_confidence}</td>
      </tr>`
    )
    .join("");

  const d2 = d2Res.data;
  const cal = d2.eta.quantile_calibration;
  document.getElementById("eta-cal-note").textContent =
    `P50 cov: ${cal.empirical_le_p50_pct}% · P90 cov: ${cal.empirical_le_p90_pct}%`;
  document.querySelector("#eta-table tbody").innerHTML = d2.eta.model_comparison
    .map(
      (m) => `<tr>
        <td>${m.model}</td>
        <td class="num">${m.mae_min}</td>
        <td class="num">${m.rmse_min}</td>
        <td class="num">${m.within_5min_pct}%</td>
      </tr>`
    )
    .join("");

  const wape = d2.demand_forecast.wape_comparison;
  document.querySelector("#wape-table tbody").innerHTML = Object.entries(wape)
    .map(
      ([k, v]) => `<tr>
        <td>${k}</td>
        <td class="num">${v.seasonal_naive_wape_pct}%</td>
        <td class="num">${v.lightgbm_wape_pct}%</td>
      </tr>`
    )
    .join("");

  const cod = d2.cod_risk;
  document.getElementById("cod-summary").textContent =
    `PR-AUC ${cod.pr_auc} · Recall@10% ${(cod.recall_at_top_10_pct * 100).toFixed(1)}%`;
  document.querySelector("#shap-table tbody").innerHTML = cod.top_shap_features
    .slice(0, 6)
    .map(
      (s) => `<tr>
        <td class="mono">${s.feature}</td>
        <td class="num">${s.mean_abs_shap}</td>
      </tr>`
    )
    .join("");

  const prep = d2.prep_time;
  document.getElementById("prep-grid").innerHTML = `
    <div class="prep-card"><span>Prep MAE</span><strong>${prep.prep_mae_min} min</strong></div>
    <div class="prep-card"><span>Fixed-Buffer Wait</span><strong>${prep.baseline_fixed_buffer_wait_min} min</strong></div>
    <div class="prep-card"><span>JIT Wait</span><strong>${prep.jit_dispatch_wait_min} min</strong></div>
    <div class="prep-card"><span>Wait Saved</span><strong>${prep.wait_saved_per_order_min} min</strong></div>
    <div class="prep-card"><span>Wait Reduction</span><strong>${prep.wait_reduction_pct}%</strong></div>
    <div class="prep-card"><span>Fleet Saved (25k/d)</span><strong>${prep.projected_daily_hours_saved_at_25k_orders.toLocaleString()} h</strong></div>
  `;

  const c = chartGridColors();
  renderChart("chart-eta-mae", {
    type: "bar",
    data: {
      labels: d2.eta.model_comparison.map((m) => m.model),
      datasets: [{
        label: "MAE (min)",
        data: d2.eta.model_comparison.map((m) => m.mae_min),
        backgroundColor: d2.eta.model_comparison.map((m) =>
          m.model === "LightGBM" ? "#1e6b43" : (m.model === "OSRM Baseline" ? "#c8431d" : "#5a5e58")
        ),
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { ticks: { color: c.tick }, grid: { display: false } },
        y: { ticks: { color: c.tick }, grid: { color: c.grid } },
      },
    },
  });

  renderChart("chart-eta-cal", {
    type: "bar",
    data: {
      labels: ["P10", "P50", "P90"],
      datasets: [
        { label: "Target %", data: [10, 50, 90], backgroundColor: "#5a5e58" },
        {
          label: "Empirical %",
          data: [cal.empirical_le_p10_pct, cal.empirical_le_p50_pct, cal.empirical_le_p90_pct],
          backgroundColor: "#1e6b43",
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        x: { ticks: { color: c.tick }, grid: { display: false } },
        y: { max: 100, ticks: { color: c.tick }, grid: { color: c.grid } },
      },
    },
  });

  renderChart("chart-wape", {
    type: "bar",
    data: {
      labels: Object.keys(wape),
      datasets: [
        { label: "Seasonal Naive %", data: Object.values(wape).map((v) => v.seasonal_naive_wape_pct), backgroundColor: "#5a5e58" },
        { label: "LightGBM %", data: Object.values(wape).map((v) => v.lightgbm_wape_pct), backgroundColor: "#1e6b43" },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        x: { ticks: { color: c.tick }, grid: { display: false } },
        y: { ticks: { color: c.tick }, grid: { color: c.grid } },
      },
    },
  });

  const shapTop = cod.top_shap_features.slice(0, 6).reverse();
  renderChart("chart-shap", {
    type: "bar",
    data: {
      labels: shapTop.map((s) => s.feature),
      datasets: [{
        label: "Mean |SHAP|",
        data: shapTop.map((s) => s.mean_abs_shap),
        backgroundColor: "#c8431d",
      }],
    },
    options: {
      indexAxis: "y",
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { ticks: { color: c.tick }, grid: { color: c.grid } },
        y: { ticks: { color: c.tick }, grid: { display: false } },
      },
    },
  });
}

populateHubSelects();
loadHealth();
loadOverview();
loadBenchmarkAndDay2();
loadDay3VRP();
loadDay4SimRL();
initAgentsUI();

async function loadDay3VRP() {
  try {
    const res = await fetch("/analytics/day3").then((r) => r.json());
    const d3 = res.data;
    const vs2opt = d3.km_reduction_vs_2opt_pct != null ? d3.km_reduction_vs_2opt_pct : d3.km_reduction_vs_rider_baseline_pct;
    document.getElementById("vrp-km-save").textContent = `-${vs2opt}%`;
    document.getElementById("vrp-target-note").textContent =
      `vs 2-Opt (-${d3.km_reduction_vs_rider_baseline_pct}% vs FIFO) · ${d3.target_15pct_achieved ? "Target >= 15%: ACHIEVED" : "Target >= 15%: Not met"}`;
    document.getElementById("vrp-stops").textContent = d3.total_stops_after_cod_gate;
    document.getElementById("vrp-cod-held").textContent =
      `Deferred high-risk COD: ${d3.held_unconfirmed_cod_orders.length}`;
    document.getElementById("vrp-pdp").textContent = d3.pdp_pairs_count;
    document.getElementById("vrp-stability").textContent = `${d3.rolling_horizon.mean_stability_pct}%`;

    document.querySelector("#vrp-cmp-table tbody").innerHTML = d3.baseline_vs_ortools
      .map(
        (r) => `<tr>
          <td>${r.solver}</td>
          <td class="num">${r.total_km}</td>
          <td class="num">${r.total_time_min}</td>
          <td class="num">${r.on_time_pct}%</td>
          <td class="num">${r.express_on_time_pct != null ? r.express_on_time_pct + "%" : "—"}</td>
          <td class="num">${r.workload_gini}</td>
        </tr>`
      )
      .join("");

    document.querySelector("#vrp-tf-table tbody").innerHTML = d3.fairness_tradeoff
      .map(
        (t) => `<tr>
          <td>${t.regime}</td>
          <td class="num">${t.total_km}</td>
          <td class="num">${t.on_time_pct}%</td>
          <td class="num">${t.express_on_time_pct != null ? t.express_on_time_pct + "%" : "—"}</td>
          <td class="num">${t.workload_gini}</td>
          <td class="num">${t.max_min_span_km}</td>
        </tr>`
      )
      .join("");

    const c = chartGridColors();
    renderChart("chart-vrp-cmp", {
      type: "bar",
      data: {
        labels: d3.baseline_vs_ortools.map((r) => r.solver),
        datasets: [{
          label: "Total km",
          data: d3.baseline_vs_ortools.map((r) => r.total_km),
          backgroundColor: d3.baseline_vs_ortools.map((r) =>
            r.solver.includes("GLS") ? "#1e6b43" : (r.solver.includes("Rider") ? "#c8431d" : "#5a5e58")
          ),
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          x: { ticks: { color: c.tick }, grid: { display: false } },
          y: { ticks: { color: c.tick }, grid: { color: c.grid } },
        },
      },
    });

    renderChart("chart-vrp-tradeoff", {
      type: "bar",
      data: {
        labels: d3.fairness_tradeoff.map((t) => t.regime),
        datasets: [
          { label: "Total km", data: d3.fairness_tradeoff.map((t) => t.total_km), backgroundColor: "#181a18" },
          { label: "On-Time %", data: d3.fairness_tradeoff.map((t) => t.on_time_pct), backgroundColor: "#1e6b43" },
          {
            label: "Gini (x100)",
            data: d3.fairness_tradeoff.map((t) => Number((t.workload_gini * 100).toFixed(2))),
            backgroundColor: "#c8431d",
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          x: { ticks: { color: c.tick }, grid: { display: false } },
          y: { ticks: { color: c.tick }, grid: { color: c.grid } },
        },
      },
    });
  } catch {
    // Day 3 metrics optional
  }
}


async function loadDay4SimRL() {
  try {
    const res = await fetch("/analytics/day4").then((r) => r.json());
    const d4 = res.data;
    const val = d4.digital_twin_validation || {};
    document.getElementById("d4-cal-delta").textContent =
      val.calibration_diff_min != null ? `${val.calibration_diff_min} min` : "—";
    document.getElementById("d4-cal-note").textContent =
      `Sim ${val.simulated_greedy_mean_min ?? "—"}m vs Hist ${val.historical_mean_delivery_min ?? "—"}m`;

    const pols = d4.policy_benchmark_10d || [];
    const bestPol = [...pols].sort((a, b) => b.mean_on_time_pct - a.mean_on_time_pct)[0];
    if (bestPol) {
      document.getElementById("d4-best-pol").textContent = bestPol.policy;
      document.getElementById("d4-best-ontime").textContent =
        `On-Time: ${bestPol.mean_on_time_pct}% · ${bestPol.mean_km_per_order} km/ord`;
    }

    const rl = d4.rl_repositioning || {};
    const rlCmp = rl.comparison || [];
    const ppo = rlCmp.find((x) => x.policy.includes("PPO")) || {};
    const stat = rlCmp.find((x) => x.policy.includes("Static")) || {};
    document.getElementById("d4-ppo-rew").textContent = ppo.mean_episode_reward ?? "—";
    document.getElementById("d4-ppo-unmet").textContent = `Unmet backlog: ${ppo.mean_unmet_orders ?? "—"}`;
    document.getElementById("d4-static-rew").textContent = stat.mean_episode_reward ?? "—";

    document.querySelector("#d4-pol-table tbody").innerHTML = pols
      .map(
        (r) => `<tr>
          <td>${r.policy}</td>
          <td class="num">${r.mean_on_time_pct}%</td>
          <td class="num">${r.mean_delivery_min}</td>
          <td class="num">${r.mean_km_per_order}</td>
          <td class="num">${r.mean_cost_per_order_pkr}</td>
        </tr>`
      )
      .join("");

    document.querySelector("#d4-rl-table tbody").innerHTML = rlCmp
      .map(
        (r) => `<tr>
          <td>${r.policy}</td>
          <td class="num">${r.mean_episode_reward}</td>
          <td class="num">${r.mean_orders_served}</td>
          <td class="num">${r.mean_unmet_orders}</td>
          <td class="num">${r.mean_deadhead_km}</td>
        </tr>`
      )
      .join("");

    const assess = rl.honest_assessment || {};
    document.getElementById("d4-rl-notes").textContent =
      `Where RL helped: ${assess.where_rl_helped || ""} | Where it didn't: ${assess.where_rl_did_not_help || ""}`;

    const c = chartGridColors();
    renderChart("chart-d4-policy", {
      type: "bar",
      data: {
        labels: pols.map((p) => p.policy),
        datasets: [
          { label: "On-Time %", data: pols.map((p) => p.mean_on_time_pct), backgroundColor: "#1e6b43" },
          { label: "Cost (PKR / 2)", data: pols.map((p) => Number((p.mean_cost_per_order_pkr / 2).toFixed(1))), backgroundColor: "#181a18" },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          x: { ticks: { color: c.tick }, grid: { display: false } },
          y: { ticks: { color: c.tick }, grid: { color: c.grid } },
        },
      },
    });

    const curve = rl.training_reward_curve || [];
    renderChart("chart-d4-rl", {
      type: "line",
      data: {
        labels: curve.map((_, idx) => `Ep ${idx + 1}`),
        datasets: [{
          label: "Episode Reward",
          data: curve,
          borderColor: "#c8431d",
          borderWidth: 2,
          pointRadius: 1.5,
          tension: 0.2,
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          x: { ticks: { color: c.tick, maxTicksLimit: 9 }, grid: { display: false } },
          y: { ticks: { color: c.tick }, grid: { color: c.grid } },
        },
      },
    });
  } catch {
    // Day 4 metrics optional
  }
}

function initAgentsUI() {
  async function sendCustomerMsg(msg) {
    document.getElementById("cust-reply-box").textContent = "Calling grounded tools...";
    const res = await fetch("/agents/customer", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: msg }),
    }).then((r) => r.json());
    document.getElementById("cust-reply-box").textContent =
      `Reply: ${res.reply}\n\nTool Used: ${res.tool_used}\nTool Output: ${JSON.stringify(res.tool_output, null, 2)}`;
  }

  async function sendOpsMsg(msg) {
    document.getElementById("ops-reply-box").textContent = "Querying platform metrics...";
    const res = await fetch("/agents/copilot", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: msg }),
    }).then((r) => r.json());
    document.getElementById("ops-reply-box").textContent = res.answer;
  }

  document.getElementById("cust-send-btn").addEventListener("click", () => {
    sendCustomerMsg(document.getElementById("cust-msg-input").value);
  });
  document.querySelectorAll(".cust-chip").forEach((ch) => {
    ch.addEventListener("click", () => {
      document.getElementById("cust-msg-input").value = ch.dataset.msg;
      sendCustomerMsg(ch.dataset.msg);
    });
  });

  document.getElementById("ops-send-btn").addEventListener("click", () => {
    sendOpsMsg(document.getElementById("ops-msg-input").value);
  });
  document.querySelectorAll(".ops-chip").forEach((ch) => {
    ch.addEventListener("click", () => {
      document.getElementById("ops-msg-input").value = ch.dataset.msg;
      sendOpsMsg(ch.dataset.msg);
    });
  });

  fetch("/agents/daily-summary")
    .then((r) => r.json())
    .then((d) => {
      document.getElementById("ops-reply-box").textContent = d.summary;
    })
    .catch(() => {});
}


async function runLiveMLPredict() {
  const dist = Number(document.getElementById("ml-dist").value) || 5.4;
  const hour = Number(document.getElementById("ml-hour").value) || 19;
  const stops = Number(document.getElementById("ml-stops").value) || 0;
  const val = Number(document.getElementById("ml-val").value) || 2500;
  const isRain = document.getElementById("ml-rain").value === "true";

  const [etaRes, codRes] = await Promise.all([
    fetch("/ml/predict-eta", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ road_distance_km: dist, hour, is_rain: isRain, stops_ahead: stops }),
    }).then((r) => r.json()),
    fetch("/ml/predict-cod-risk", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ order_value_pkr: val, estimated_duration_min: 18 + dist * 2.2, hour, is_rain: isRain }),
    }).then((r) => r.json()),
  ]);

  const liveRes = await fetch("/ml/live-eta", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      remaining_km: Math.max(0.5, dist * 0.55),
      elapsed_min: 10.0,
      traffic_multiplier: etaRes.traffic_factor || 1.25,
      stops_remaining: Math.max(0, stops - 1),
      prep_completed: true,
    }),
  }).then((r) => r.json());

  document.getElementById("ml-eta-range").textContent = `${etaRes.customer_range_msg} (${etaRes.confidence_level})`;
  document.getElementById("ml-eta-q").textContent = `${etaRes.p50_min} / ${etaRes.p90_min} min`;
  document.getElementById("ml-live-upd").textContent = liveRes.customer_range_msg;
  document.getElementById("ml-cod-out").textContent = `${codRes.risk_tier} (${(codRes.cod_refusal_prob * 100).toFixed(1)}%)`;
}

document.getElementById("run-ml-predict-btn")?.addEventListener("click", runLiveMLPredict);
runLiveMLPredict().catch(() => {});

// --- DAY 5: LIVE OPS MAP, RIDER APP, CUSTOMER TRACKING, CEO IMPACT & 8-STEP DEMO ---
function initLiveOpsMap() {
  if (liveOpsMap) {
    setTimeout(() => liveOpsMap.invalidateSize(), 120);
    return;
  }
  const el = document.getElementById("liveops-map");
  if (!el || typeof L === "undefined") return;
  liveOpsMap = L.map("liveops-map").setView([31.505, 74.33], 12);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 18,
    attribution: "&copy; OpenStreetMap",
  }).addTo(liveOpsMap);
  liveOpsLayer = L.layerGroup().addTo(liveOpsMap);
}

function renderFleetOnMap(snap) {
  if (!snap) return;
  document.getElementById("rt-fleet-total").textContent = snap.total_riders ?? 800;
  document.getElementById("rt-active-riders").textContent = snap.active_riders ?? "—";
  document.getElementById("rt-store-backend").textContent = `State store: ${snap.store_backend || "in-memory"}`;
  document.getElementById("rt-pings-total").textContent = snap.total_pings_processed ?? 0;
  document.getElementById("rt-geofences").textContent = snap.geofence_triggers ?? 0;

  if (liveOpsLayer) {
    liveOpsLayer.clearLayers();
    (snap.hubs || []).forEach((h) => {
      L.circleMarker([h.latitude, h.longitude], {
        radius: 6,
        color: "#181a18",
        fillColor: "#181a18",
        fillOpacity: 0.9,
      })
        .bindPopup(`Hub: ${h.hub_name}`)
        .addTo(liveOpsLayer);
    });
    (snap.riders || []).forEach((r) => {
      const col = r.status === "arriving" ? "#1e6b43" : r.status === "en_route" ? "#c8431d" : "#5a5e58";
      L.circleMarker([r.latitude, r.longitude], {
        radius: r.active_order_id ? 6 : 4,
        color: col,
        fillColor: col,
        fillOpacity: 0.85,
      })
        .bindPopup(`${r.name} · ${r.status} · ${r.speed_kmh} km/h`)
        .addTo(liveOpsLayer);
    });
    (snap.orders || []).forEach((o) => {
      if (o.status !== "delivered") {
        L.circle([o.dest_latitude, o.dest_longitude], {
          radius: 150,
          color: "#1e6b43",
          weight: 1.5,
          fillOpacity: 0.08,
        })
          .bindPopup(`${o.order_id} (${o.eta_range})`)
          .addTo(liveOpsLayer);
      }
    });
  }
}

async function refreshRealtimeState() {
  try {
    const res = await fetch("/realtime/state?sample_riders=80").then((r) => r.json());
    renderFleetOnMap(res.data);
    await refreshRiderView();
    await refreshCustomerTrack();
  } catch {
    // optional
  }
}

async function refreshRiderView() {
  const rid = document.getElementById("rider-select")?.value;
  if (!rid) return;
  try {
    const res = await fetch(`/realtime/rider/${rid}`).then((r) => r.json());
    document.getElementById("rider-app-box").textContent = JSON.stringify(res.data, null, 2);
  } catch {
    document.getElementById("rider-app-box").textContent = "Rider state unavailable.";
  }
}

async function refreshCustomerTrack() {
  const oid = (document.getElementById("track-ord-input")?.value || "ORD-1001").trim();
  try {
    const res = await fetch(`/realtime/track/${encodeURIComponent(oid)}`).then((r) => r.json());
    document.getElementById("cust-track-box").textContent = JSON.stringify(res.data, null, 2);
  } catch {
    document.getElementById("cust-track-box").textContent = `Order ${oid} not found.`;
  }
}

function initLiveOpsUI() {
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  try {
    const ws = new WebSocket(`${proto}//${location.host}/ws/tracking`);
    ws.onopen = () => {
      document.getElementById("rt-ws-status").textContent = "WebSocket: LIVE (/ws/tracking)";
    };
    ws.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data);
        if (msg.snapshot) renderFleetOnMap(msg.snapshot);
        if (msg.type && msg.type !== "heartbeat") {
          const log = document.getElementById("rt-stream-log");
          log.textContent = `[${new Date().toLocaleTimeString()}] ${msg.type}: ${JSON.stringify(msg).slice(0, 140)}\n` + log.textContent.slice(0, 500);
        }
      } catch {
        // ignore parse errors
      }
    };
    ws.onerror = () => {
      document.getElementById("rt-ws-status").textContent = "WebSocket fallback: REST polling";
    };
  } catch {
    document.getElementById("rt-ws-status").textContent = "WebSocket fallback: REST polling";
  }

  document.getElementById("rt-tick-btn")?.addEventListener("click", async () => {
    const res = await fetch("/realtime/tick?n_riders=80", { method: "POST" }).then((r) => r.json());
    document.getElementById("rt-stream-log").textContent =
      `Tick: ${res.data.ticks_processed} pings, ${res.data.geofence_hits.length} geofence triggers\n` +
      document.getElementById("rt-stream-log").textContent.slice(0, 500);
    await refreshRealtimeState();
  });

  document.getElementById("rt-dispatch-btn")?.addEventListener("click", async () => {
    const randId = `ORD-${Math.floor(2000 + Math.random() * 7900)}`;
    const res = await fetch("/realtime/dispatch", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        order_id: randId,
        customer_name: "Demo Customer",
        area: "Gulberg III",
        address: "Main Boulevard, Gulberg III, Lahore",
        dest_latitude: 31.5112 + (Math.random() - 0.5) * 0.02,
        dest_longitude: 74.3425 + (Math.random() - 0.5) * 0.02,
        weight_kg: 1.9,
        cod_amount_pkr: 2450,
      }),
    }).then((r) => r.json());
    document.getElementById("track-ord-input").value = randId;
    document.getElementById("rt-stream-log").textContent =
      `Dispatched ${randId} -> ${res.data.assigned_rider_id} in ${res.data.dispatch_latency_ms} ms (ETA ${res.data.eta_range})\n` +
      document.getElementById("rt-stream-log").textContent.slice(0, 500);
    await refreshRealtimeState();
  });

  document.getElementById("rider-select")?.addEventListener("change", refreshRiderView);
  document.getElementById("rider-ping-btn")?.addEventListener("click", async () => {
    const rid = document.getElementById("rider-select").value;
    const rRes = await fetch(`/realtime/rider/${rid}`).then((r) => r.json());
    const ord = rRes.data.active_order;
    const rdr = rRes.data.rider;
    const lat = ord ? ord.dest_latitude - 0.0002 : rdr.latitude + 0.0004;
    const lon = ord ? ord.dest_longitude - 0.0002 : rdr.longitude + 0.0004;
    await fetch("/realtime/ping", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ rider_id: rid, latitude: lat, longitude: lon, speed_kmh: 22.0 }),
    });
    await refreshRealtimeState();
  });
  document.getElementById("rider-deliver-btn")?.addEventListener("click", async () => {
    const rid = document.getElementById("rider-select").value;
    await fetch(`/realtime/rider/${rid}/deliver`, { method: "POST" });
    await refreshRealtimeState();
  });
  document.getElementById("track-ord-btn")?.addEventListener("click", refreshCustomerTrack);
  refreshRealtimeState();
}

async function loadDay5Impact() {
  try {
    const res = await fetch("/analytics/day5").then((r) => r.json());
    const d5 = res.data;
    const sav = d5.savings_pkr || {};
    const lt = d5.load_test || {};
    const ab = d5.ab_test_design || {};

    document.getElementById("d5-pkr-full").textContent = `PKR ${(sav.total_monthly_full_pkr / 1e6).toFixed(2)}M`;
    document.getElementById("d5-pkr-cons").textContent =
      `50% Pilot: PKR ${(sav.total_monthly_conservative_50pct_pkr / 1e6).toFixed(2)}M/mo`;
    document.getElementById("d5-km-saved").textContent = `${Number(sav.daily_km_saved || 0).toLocaleString()} km`;
    document.getElementById("d5-fuel-saved").textContent =
      `Fuel: ${Number(sav.monthly_fuel_litres_saved || 0).toLocaleString()} L/mo`;
    document.getElementById("d5-ping-tput").textContent =
      `${Number(lt.achieved_ping_throughput_per_s || 0).toLocaleString()} pings/s`;
    document.getElementById("d5-disp-lat").textContent =
      `Dispatch p95: ${lt.dispatch_latency_ms?.p95 ?? "—"} ms (${lt.sla_passed ? "PASSED" : "FAIL"})`;
    document.getElementById("d5-ab-days").textContent = `${ab.recommended_duration_days || 7} Days`;
    document.getElementById("d5-ab-sample").textContent =
      `${Number(ab.clustered_orders_per_arm || 0).toLocaleString()} ord/arm · MDE ${ab.mde_late_rate_pp}pp`;

    document.querySelector("#d5-cmp-table tbody").innerHTML = (d5.comparison_table || [])
      .map(
        (r) => `<tr>
          <td>${r.metric}</td>
          <td class="num">${r.current_ops}</td>
          <td class="num">${r.raftarexpress}</td>
          <td class="num"><strong>${r.delta}</strong></td>
        </tr>`
      )
      .join("");

    const c = chartGridColors();
    renderChart("chart-d5-savings", {
      type: "bar",
      data: {
        labels: ["Fuel Saved", "Failed COD Saved", "Fleet Capacity"],
        datasets: [
          {
            label: "Full Rollout (PKR M/mo)",
            data: [sav.monthly_fuel_pkr / 1e6, sav.monthly_cod_pkr / 1e6, sav.monthly_fleet_capacity_pkr / 1e6].map((v) =>
              Number(v.toFixed(2))
            ),
            backgroundColor: "#1e6b43",
          },
          {
            label: "50% Pilot (PKR M/mo)",
            data: [sav.monthly_fuel_pkr / 2e6, sav.monthly_cod_pkr / 2e6, sav.monthly_fleet_capacity_pkr / 2e6].map(
              (v) => Number(v.toFixed(2))
            ),
            backgroundColor: "#c8431d",
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          x: { ticks: { color: c.tick }, grid: { display: false } },
          y: { ticks: { color: c.tick }, grid: { color: c.grid } },
        },
      },
    });

    renderChart("chart-d5-load", {
      type: "bar",
      data: {
        labels: ["GPS Pings/sec (x1k scale)", "Dispatches/sec"],
        datasets: [
          {
            label: "Required SLA Rate",
            data: [Number(((lt.required_sustained_ping_rate_per_s || 80) / 1000).toFixed(3)), lt.required_peak_dispatch_rate_per_s || 0.87],
            backgroundColor: "#5a5e58",
          },
          {
            label: "Achieved Rate",
            data: [Number(((lt.achieved_ping_throughput_per_s || 0) / 1000).toFixed(2)), lt.achieved_dispatch_throughput_per_s || 0],
            backgroundColor: "#1e6b43",
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          x: { ticks: { color: c.tick }, grid: { display: false } },
          y: { ticks: { color: c.tick }, grid: { color: c.grid } },
        },
      },
    });
  } catch {
    // Day 5 metrics optional
  }
}

async function runDemoStep(step) {
  const out = document.getElementById("demo-output-box");
  if (step === "1") {
    const r = await fetch("/addresses/resolve", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ raw_address: "Ghar # 24, Gali 8, DHA Phase 6, LUMS ke paas, Lhr" }),
    }).then((res) => res.json());
    return `[1. Messy Address Geocoded]\nLat/Lon: ${r.latitude}, ${r.longitude} · Method: ${r.resolution_method} · Conf: ${r.confidence_score}\nParsed: ${JSON.stringify(r.parsed_components)}`;
  }
  if (step === "2") {
    const r = await fetch("/ml/predict-eta", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ road_distance_km: 6.2, hour: 19, is_rain: false, stops_ahead: 3 }),
    }).then((res) => res.json());
    return `[2. Conformal ETA Range]\nCustomer Window: ${r.customer_range_msg} (${r.confidence_level}) | P10=${r.p10_min}m, P50=${r.p50_min}m, P90=${r.p90_min}m`;
  }
  if (step === "3") {
    const r = await fetch("/analytics/day2").then((res) => res.json());
    const df = r.data.demand_forecast || {};
    return `[3. Tomorrow's 24h H3 Demand Heatmap]\nForecasted Cells: ${df.h3_cells_forecasted} Lahore Res-8 Hexagons | LightGBM WAPE: ${df.wape_comparison?.overall?.lightgbm_wape_pct}% (Seasonal Naive: ${df.wape_comparison?.overall?.seasonal_naive_wape_pct}%) | Rain WAPE: ${df.wape_comparison?.rain_days?.lightgbm_wape_pct}%`;
  }
  if (step === "4") {
    const r = await fetch("/ml/predict-cod-risk", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ order_value_pkr: 6800, estimated_duration_min: 38, hour: 21, is_rain: true, is_ramadan: true }),
    }).then((res) => res.json());
    return `[4. High-Risk COD Order Flagged]\nRisk Tier: ${r.risk_tier} (p=${(r.cod_refusal_prob * 100).toFixed(1)}%) · Recommended Action: ${r.recommended_action}`;
  }
  if (step === "5") {
    const r = await fetch("/analytics/day3").then((res) => res.json());
    const d3 = r.data;
    return `[5. Optimized VRP Route vs Rider Baseline]\n54-Stop Hub: OR-Tools GLS (-${d3.km_reduction_vs_rider_baseline_pct}% vs Rider FIFO) | 12-Hub Fleet: -${d3.citywide_12_hub_benchmark?.km_reduction_vs_2opt_pct}% vs 2-Opt | Extrapolated 800-Rider Saved: ${d3.citywide_12_hub_benchmark?.extrapolated_800_rider_km_saved} km/day`;
  }
  if (step === "6") {
    const dRes = await fetch("/realtime/dispatch", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ order_id: "ORD-DEMO", customer_name: "CEO Demo", area: "Gulberg III", address: "Liberty Market, Lahore", dest_latitude: 31.5126, dest_longitude: 74.3436 }),
    }).then((res) => res.json());
    const d4 = await fetch("/analytics/day4").then((res) => res.json());
    return `[6. Live Dispatch & RL Repositioning]\nDispatched ORD-DEMO -> ${dRes.data.assigned_rider_id} in ${dRes.data.dispatch_latency_ms} ms (ETA ${dRes.data.eta_range})\nRL Assessment: ${d4.data.rl_repositioning?.honest_assessment?.where_rl_helped}`;
  }
  if (step === "7") {
    const r = await fetch("/agents/customer", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: "Mera parcel ORD-1001 kahan hai?" }),
    }).then((res) => res.json());
    return `[7. UrduLish Customer Agent (Grounded)]\nReply: ${r.reply}\nTool Used: ${r.tool_used}`;
  }
  if (step === "8") {
    const r = await fetch("/analytics/day5").then((res) => res.json());
    const s = r.data.savings_pkr || {};
    return `[8. Monthly PKR Savings Summary (25,000 Orders/Day)]\nFull Rollout: PKR ${Number(s.total_monthly_full_pkr).toLocaleString()}/month (PKR ${Number(s.total_annual_full_pkr).toLocaleString()}/year)\n50% Conservative Pilot: PKR ${Number(s.total_monthly_conservative_50pct_pkr).toLocaleString()}/month · Load Test SLA: ${r.data.load_test?.sla_passed ? "PASSED" : "FAIL"}`;
  }
  return "";
}

function initDemoRunner() {
  document.querySelectorAll(".demo-step-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const box = document.getElementById("demo-output-box");
      box.textContent = `Running Step ${btn.dataset.step}...`;
      box.textContent = await runDemoStep(btn.dataset.step);
    });
  });
  document.getElementById("run-full-demo-btn")?.addEventListener("click", async () => {
    const box = document.getElementById("demo-output-box");
    box.textContent = "Running full 8-step Executive Demo...\n\n";
    const results = [];
    for (let i = 1; i <= 8; i++) {
      results.push(await runDemoStep(String(i)));
    }
    box.textContent = results.join("\n\n");
  });
}

initLiveOpsUI();
loadDay5Impact();
initDemoRunner();
