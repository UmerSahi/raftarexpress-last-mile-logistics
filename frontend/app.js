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
};

let routeMap = null;
let routeLayer = null;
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
}

document.querySelectorAll(".nav-item").forEach((btn) => {
  btn.addEventListener("click", () => switchView(btn.dataset.view));
});

document.addEventListener("keydown", (e) => {
  if (e.target.tagName === "INPUT" || e.target.tagName === "SELECT") return;
  const keys = { "1": "overview", "2": "maps", "3": "routing", "4": "addresses", "5": "models", "6": "vrp", "7": "simrl", "8": "agents" };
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
