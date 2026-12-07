# RaftarExpress — CEO & Operations Head Presentation Deck & 10-Minute Live Demo Script

## Part A: 12-Slide Executive Presentation Outline

1. **Title Slide — RaftarExpress AI Logistics Engine**: Cutting Lahore last-mile distance, eliminating phantom ETAs, and saving **PKR 18.98M/month** (Full) / **PKR 9.49M/month** (50% Conservative Pilot).
2. **The Lahore Operational Challenge**: Messy Roman Urdu addresses (`Ghar # 24, near LUMS`), `9.81%` historical late rate, `4.48%` COD refusals, and ad-hoc FIFO routing across 800 motorbikes.
3. **Geospatial Backbone (Day 1)**: `141,362` cleaned OSM road nodes, `1.47x` average Lahore road detour over straight-line distance, `112` active H3 Res-8 zones, and `1.63M` PostGIS orders.
4. **Pakistani Address Intelligence**: Deterministic + Fuzzy + LLM-ready parser resolving `87.5%` citywide (`100%` landmark-dependent & Roman Urdu within `<50 m` median error) while refusing to hallucinate ambiguous pins.
5. **Calibrated ETA & Predictive Operations (Day 2)**: LightGBM improves MAE from `4.97m` (OSRM) to **`3.43m`** (`78.64%` within +-5m), with conformal calibration locking **`80.47%`** empirical 80%-interval coverage + `2.26 min/order` JIT prep savings.
6. **COD Refusal Gate**: Gradient-boosted risk scoring flags **High (`195`) & Critical (`18`)** orders in test telemetry for pre-dispatch confirmation rather than blind dispatch.
7. **OR-Tools Fleet Optimization (Day 3)**: Enforces 25 kg bike limits, <1 PM express windows, pickup-delivery pairs, and **solver-level 30-min prayer breaks** (`SetBreakIntervalsOfVehicle`), saving **`14.01%`** vs 2-Opt across all 12 hubs (`2,314 km/day` extrapolated) and keeping rolling-horizon stability at **`85.39%`**.
8. **Digital Twin & RL Repositioning (Day 4)**: Calibrated within `0.01 min` (`16.09m` vs `16.08m` historical); Hungarian batching improves on-time delivery to **`99.37%`** and cuts distance from `8.053` to **`5.678 km/order`** (`-29.5%`).
9. **UrduLish AI Agent & Operations Copilot**: Customers get verified statuses/ETAs in UrduLish; hub managers ask real-time diagnostic questions backed by live PostgreSQL & model metrics.
10. **Real-Time Engine & Load Test (Day 5)**: Redis + Kafka-topic bus + `/ws/tracking` benchmarks **`146,977 GPS pings/sec`** (`1,837x` required 80 pings/sec rate) and **`1,907 dispatches/sec`** (`p95 = 0.81 ms`) with `25/25` automated 150 m geofence alerts.
11. **Financial Impact in PKR (25,000 Orders/Day)**:
    - Fuel Saved: `39,583 L/mo` (**PKR `10.29M/mo`**)
    - Failed COD Saved: **PKR `0.58M/mo`**
    - Fleet Capacity Freed (`193` bikes / `+24.1%` headroom): **PKR `8.11M/mo`**
    - Total: **PKR `18.98M/mo` (`PKR 227.7M/yr`)** | Conservative 50% Pilot: **PKR `9.49M/mo`**
12. **Rollout Plan — Switchback A/B Test**: 7-day Cluster-Randomized 2h Switchback across all 12 hubs (`12,631` orders/arm, 20-min washout, strict SLA & calibration auto-rollback guardrails).

---

## Part B: 10-Minute Live Demo Runbook (Use UI View 10 or `curl`)

Open the live Console -> **View 10 (`0 · CEO Impact & Demo`)** and click **Run Full 8-Step Live Demo**, or walk through step-by-step (~75 seconds per demo):

| Min | Required Demo Beat | Console Action / Live API Call | Expected Verified Output |
| :--- | :--- | :--- | :--- |
| 0:00–1:15 | **1. Messy address geocoded** | View 4 / Demo Step 1 -> `POST /addresses/resolve` (`Ghar # 24, Gali 8, DHA Phase 6, LUMS ke paas, Lhr`) | Resolves `(31.4697, 74.4090)` via landmark/society match; never hallucinates missing streets. |
| 1:15–2:20 | **2. ETA range** | View 5 / Demo Step 2 -> `POST /ml/predict-eta` | Returns conformal calibrated window (e.g. `15–25 min`) matching `P10 / P50 / P90`. |
| 2:20–3:30 | **3. Tomorrow's demand heatmap** | View 2 & View 5 / Demo Step 3 -> `GET /analytics/day2` & `/maps/h3_order_density.html` | Interactive Leaflet H3 Res-8 heatmap + 24h LightGBM forecast across `112` cells (`77.26%` WAPE vs `86.84%` Naive). |
| 3:30–4:45 | **4. High-risk COD order flagged** | View 5 / Demo Step 4 -> `POST /ml/predict-cod-risk` (`PKR 6800`, rain, night) | Flags **High/Critical** risk tier + `Confirm COD via WhatsApp/IVR before dispatch`. |
| 4:45–6:10 | **5. Optimized route vs rider's route** | View 3 & View 6 / Demo Step 5 -> `GET /analytics/day3` | Shows 141k-node OSM road route + OR-Tools `-66.18%` vs Rider FIFO and `-14.01%` vs 2-Opt citywide with 30m prayer break. |
| 6:10–7:30 | **6. Live dispatch & RL repositioning** | View 9 (`Live Ops`) / Demo Step 6 -> `POST /realtime/dispatch` + `Simulate Fleet Tick` + View 7 | Assigns rider in `< 2 ms`, pushes live WebSocket update & 150 m geofence trigger + shows PPO dinner-peak repositioning. |
| 7:30–8:45 | **7. "Mera parcel kahan hai?"** | View 8 & View 9 / Demo Step 7 -> `POST /agents/customer` | Replies in grounded UrduLish with verified `ORD-1001` status & ETA (`25–35 min`), never inventing answers for unknown IDs. |
| 8:45–10:00 | **8. Savings summary & A/B rollout** | View 10 / Demo Step 8 -> `GET /analytics/day5` | Presents **PKR 18.98M/mo** (`PKR 9.49M/mo` conservative), `146.9k pings/s` load test proof, and 7-day switchback A/B plan. |
