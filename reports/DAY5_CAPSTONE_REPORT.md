# RaftarExpress — Day 5 Capstone: Real-Time System, Impact Evaluation & Handover

## 1. Real-Time Tracking, Dispatch & Load Test (`800 Riders @ 10s`, `25,000 Orders/Day`)
- **State Store & Streaming Bus**: Redis Hash (`riders:live`) + in-memory fallback with Kafka-topic streams (`gps.pings`, `dispatch.events`, `eta.updates`, `geofence.alerts`) and live WebSocket push (`/ws/tracking`).
- **GPS Ping Load Test**: `4000` pings across `800` riders in `0.0272s` -> **`146977.2 pings/sec`** (Required steady rate: `80.0 pings/sec` -> **`1837.2x` headroom**).
- **Ping Latency**: `p50 = 0.0062 ms`, `p95 = 0.0072 ms`, `p99 = 0.0139 ms`.
- **Order Dispatch Load Test**: `800` dispatches in `0.4194s` -> **`1907.3 dispatches/sec`** (`p95 = 0.8091 ms` vs `<50 ms` target).
- **Geofencing (`150 m` radius)**: `25/25` automated `GEOFENCE_ARRIVAL` alerts verified.
- **Load Test Verdict**: **`PASSED`**

## 2. Current Operations vs RaftarExpress Platform Impact
| Metric | Current Operations | RaftarExpress Platform | Delta | Measured Evidence |
| :--- | :---: | :---: | :---: | :--- |
| Distance per Order (km) | 8.053 | 5.678 | **-29.5%** | Day 4 SimPy 10-Day Benchmark (Greedy vs Hungarian) |
| Multi-Stop Routing (12 Hubs vs 2-Opt) | 495.4 km | 425.9 km | **-14.01%** | Day 3 OR-Tools GLS across 12 Lahore Hubs |
| Monthly Fleet Fuel (Litres) | 134217 | 94633 | **-39,583 L/mo** | 25k ord/day @ 45.0 km/L, PKR 260/L |
| Simulated On-Time Delivery % | 98.4% | 99.37% | **+0.97 pp** | Day 4 Digital Twin (60d Historical Late Rate: 9.81%) |
| ETA Accuracy (Within +-5 min) | 65.93% (MAE 4.972m) | 78.64% (MAE 3.428m) | **+12.71 pp** | Day 2 LightGBM Quantile + Conformal Calibration |
| Failed COD Refusal Rate | 4.48% | 3.85% | **-0.63 pp (2.8% gated)** | Day 2 COD Risk Confirmation Gate |
| Riders Needed (25k orders/day) | 800 riders (63.31% util) | 607 active + 193 peak buffer | **-193 riders / +24.1% cap** | Day 4 Utilisation Reduction + JIT Prep Wait (-2.26m/ord) |

## 3. Estimated Financial Savings in PKR (`25,000 Orders/Day` / `750,000 Orders/Month`)
- **Daily / Monthly Distance Saved**: `59,375.0 km/day` (**`1,781,250 km/month`**)
- **Monthly Fuel Saved (`45 km/L @ PKR 260/L`)**: **`39,583 L`** -> **PKR `10,291,667` / month**
- **Monthly Failed COD Savings (`PKR 180/return`)**: **PKR `578,340` / month**
- **Fleet Capacity Freed**: **PKR `8,106,000` / month** (allows scaling volume or maintaining peak buffers without hiring additional riders)
- **Total Estimated Monthly Savings (Full Rollout)**: **PKR `18,976,007` / month** (**PKR `227,712,080` / year**)
- **Conservative 50% Phase-1 Pilot Estimate**: **PKR `9,488,003` / month** (**PKR `113,856,040` / year**)

## 4. Production A/B Test Design
- **Methodology**: Cluster-Randomized Temporal Switchback (12 Lahore Hubs x 2-Hour Windows) with `20-minute` washout windows to prevent rider-pool interference.
- **Power Calculation (`alpha=0.05`, `power=0.8`, `MDE=1.5 pp`)**: `5,741` unadjusted orders/arm x `2.2` cluster design effect = **`12,631` orders/arm** (**`7` days recommended** across all 12 Lahore hubs).
- **Guardrails**: Express (<1 PM) On-Time % >= 95.0%, Conformal 80% ETA Interval Coverage >= 78.0%, Rider Workload Gini <= 0.15, Zero Unverified Agent ETAs (100% tool-grounded).
- **Rollback Trigger**: Auto-revert switchback block to greedy baseline if Late Rate spikes > +2.0 pp or p95 dispatch latency > 250 ms over 15 min.
