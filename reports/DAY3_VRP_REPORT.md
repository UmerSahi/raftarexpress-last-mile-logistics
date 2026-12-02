# RaftarExpress — Day 3 VRP Optimization & Trade-Off Report

## 1. Instance Summary
- **Hub**: Lahore-Gulberg-54stops-4riders-cod-gated
- **Active Stops (after COD confirmation gate)**: `51` (Held unconfirmed high-risk COD: `3`)
- **Riders**: `4` (`25 kg` capacity limit, `8h` shift + `30 min` Zuhr/lunch break)
- **Pickup-Delivery Pairs**: `2`

## 2. Baseline vs OR-Tools Comparison
| Solver | Total km | Total Time (min) | On-Time % | TW Violations | Cap Violations | Workload Gini |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Rider-Chosen (FIFO) | 304.41 | 944.0 | 100.0% | 0 | 0 | 0.1516 |
| Nearest Neighbour | 109.11 | 425.0 | 100.0% | 0 | 0 | 0.4562 |
| Nearest Neighbour + 2-Opt | 95.45 | 389.0 | 100.0% | 0 | 0 | 0.4141 |
| OR-Tools (GLS) | 84.39 | 367.0 | 100.0% | 0 | 0 | 0.3274 |
| OR-Tools (Sim. Annealing) | 85.95 | 369.0 | 98.04% | 1 | 0 | 0.3332 |

- **Distance Reduction vs Rider-Chosen Baseline**: **`72.28%`** (Target >= 15%: **ACHIEVED**)
- **Distance Reduction vs Nearest Neighbour**: **`22.66%`**

## 3. Directional Batching & Rolling-Horizon Re-Optimization
- **Directional Sectors**: `{'sector_0': 12, 'sector_1': 7, 'sector_2': 15, 'sector_3': 14}`
- **Mean Route Stability Across 5-Min Ticks**: **`46.37%`** (in-flight stops locked)

## 4. Cost vs On-Time SLA vs Fairness Trade-Off
| Regime | Total km | On-Time % | Workload Gini | Max-Min Span (km) |
| :--- | :---: | :---: | :---: | :---: |
| Cost-First | 89.61 | 98.04% | 0.3303 | 14.4 |
| Balanced | 93.65 | 100.0% | 0.0197 | 2.42 |
| SLA-First (Express) | 93.02 | 100.0% | 0.077 | 9.43 |
| Fairness-First | 105.28 | 100.0% | 0.0016 | 0.21 |
