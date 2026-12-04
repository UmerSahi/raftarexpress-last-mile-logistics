# RaftarExpress — Day 3 VRP Optimization & Trade-Off Report

## 1. Instance Summary (Day 1 Grounded + Solver-Enforced Breaks)
- **Hub**: Lahore-Gulberg-54stops-4riders-cod-gated
- **Active Stops (after COD confirmation queue)**: `46` (Deferred to confirmation queue: `8`)
- **Riders**: `4` (`25 kg` capacity limit, `8h` shift + solver-enforced `30 min` Zuhr/lunch break via `SetBreakIntervalsOfVehicle`)
- **Pickup-Delivery Pairs**: `6`

## 2. 18-Parcel, 3 Before 1:00 PM, 25 kg Bike Limit (Lahore OSM Road Network)
- **Stops / Riders**: `18` parcels, `3` express before 1:00 PM, `25 kg` limit, real OSM road-network matrix (`lahore_drive.graphml`)
- **Rider-Chosen FIFO**: `105.59 km` | **2-Opt**: `55.28 km` | **OR-Tools GLS**: `59.92 km`
- **Reduction vs 2-Opt**: **`-8.39%`** (`43.25%` vs Rider FIFO)
- **On-Time %**: `100.0%` | **Express (<1 PM) On-Time %**: **`100.0%`**

## 3. Baseline vs OR-Tools Comparison (54-Stop Hub Instance)
| Solver | Total km | Total Time (min) | On-Time % | Express On-Time % | TW Violations | Cap Violations | Workload Gini |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Rider-Chosen (FIFO) | 203.35 | 646.0 | 100.0% | 100.0% | 0 | 0 | 0.0478 |
| Nearest Neighbour | 74.47 | 328.0 | 97.83% | 88.89% | 1 | 0 | 0.349 |
| Nearest Neighbour + 2-Opt | 69.2 | 314.0 | 95.65% | 77.78% | 2 | 0 | 0.3421 |
| OR-Tools (GLS) | 68.77 | 315.0 | 100.0% | 100.0% | 0 | 0 | 0.3452 |
| OR-Tools (Sim. Annealing) | 72.9 | 322.0 | 93.48% | 66.67% | 3 | 0 | 0.4342 |

- **Distance Reduction vs 2-Opt (Best Heuristic)**: **`0.62%`**
- **Distance Reduction vs Nearest Neighbour**: **`7.65%`**
- **Distance Reduction vs Rider-Chosen FIFO**: **`66.18%`**

## 4. 12-Hub Citywide Scaling Benchmark (216 Stops -> 800-Rider Fleet)
- **Simulated Across All 12 Lahore Hubs**: `216` stops, `24` riders in `12.23s`
- **2-Opt Total**: `495.35 km` vs **OR-Tools GLS**: `425.93 km` (**`-14.01%`**)
- **Extrapolated 800-Rider Daily Distance Saved**: **`2314.0 km/day`**

## 5. Directional Batching & Rolling-Horizon Re-Optimization
- **Directional Sectors**: `{'sector_0': 17, 'sector_1': 7, 'sector_2': 15, 'sector_3': 9}`
- **Non-Batched vs Directional-Batched Distance**: `223.88 km` -> `149.21 km` (**`-33.35%`**)
- **Mean Route Stability Across 5-Min Ticks**: **`85.39%`** (first 5 committed stops locked, 2 cancellations + 1 failed-delivery re-queue per tick)

## 6. Cost vs On-Time SLA vs Fairness Trade-Off
| Regime | Total km | On-Time % | Express On-Time % | Workload Gini | Max-Min Span (km) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Cost-First | 68.77 | 100.0% | 100.0% | 0.3452 | 13.09 |
| Balanced | 91.32 | 100.0% | 100.0% | 0.0131 | 1.46 |
| SLA-First (Express) | 115.53 | 97.83% | 88.89% | 0.0486 | 7.3 |
| Fairness-First | 90.42 | 100.0% | 100.0% | 0.0213 | 2.47 |
