"""Execute Day 3 VRP benchmarks, rolling-horizon simulation, and fairness trade-off analysis."""

from __future__ import annotations

import json
import time
from typing import Any

import matplotlib
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from app.core.config import get_settings
from app.core.logging import get_logger
from app.optimization.baselines import (
    solve_nearest_neighbour,
    solve_rider_chosen_order,
    solve_two_opt,
)
from app.optimization.fairness import (
    filter_unconfirmed_high_risk_cod,
    run_fairness_tradeoff_sweep,
)
from app.optimization.ortools_vrp import solve_ortools_vrp
from app.optimization.problem import VRPSolution, build_lahore_vrp_instance
from app.optimization.rolling_horizon import simulate_rolling_horizon

logger = get_logger(__name__)


def _sol_to_dict(sol: VRPSolution) -> dict[str, Any]:
    return {
        "solver": sol.solver_name,
        "total_km": sol.total_km,
        "total_time_min": sol.total_time_min,
        "on_time_pct": sol.on_time_pct,
        "express_on_time_pct": sol.express_on_time_pct,
        "tw_violations": sol.tw_violations,
        "capacity_violations": sol.capacity_violations,
        "workload_gini": sol.workload_gini,
        "max_min_span_km": sol.max_min_span_km,
        "unassigned_stops": sol.unassigned_stops,
    }


def _run_18_parcel_scenario(seed: int) -> dict[str, Any]:
    """Run the 18-parcel, 3-before-1pm, 25 kg single-rider scenario on the Lahore OSM road network."""
    inst = build_lahore_vrp_instance(
        n_customers=18,
        n_riders=1,
        hub_index=1,
        seed=seed,
        include_pdp_pairs=2,
        use_day1_data=True,
        use_road_network=True,
    )
    sol_rider = solve_rider_chosen_order(inst)
    sol_2opt = solve_two_opt(inst)
    sol_or = solve_ortools_vrp(
        inst,
        first_solution="PATH_CHEAPEST_ARC",
        metaheuristic="GUIDED_LOCAL_SEARCH",
        time_limit_s=3,
        tw_penalty_per_min=150,
        global_span_coeff=0,
        solver_label="OR-Tools (18-Parcel OSM)",
    )
    km_vs_2opt_pct = round(
        100.0 * (sol_2opt.total_km - sol_or.total_km) / max(sol_2opt.total_km, 1e-6), 2
    )
    km_vs_rider_pct = round(
        100.0 * (sol_rider.total_km - sol_or.total_km) / max(sol_rider.total_km, 1e-6), 2
    )
    return {
        "instance_name": inst.name,
        "n_parcels": len(inst.stops) - 1,
        "n_express_before_1pm": sum(1 for s in inst.stops[1:] if s.is_express),
        "bike_capacity_kg": inst.vehicles[0].capacity_kg,
        "road_network_matrix": True,
        "rider_baseline_km": sol_rider.total_km,
        "two_opt_km": sol_2opt.total_km,
        "ortools_km": sol_or.total_km,
        "km_reduction_vs_rider_pct": km_vs_rider_pct,
        "km_reduction_vs_2opt_pct": km_vs_2opt_pct,
        "ortools_on_time_pct": sol_or.on_time_pct,
        "ortools_express_on_time_pct": sol_or.express_on_time_pct,
    }


def _run_12_hub_citywide_benchmark(seed: int) -> dict[str, Any]:
    """Benchmark OR-Tools across all 12 Lahore hubs (216 stops, 24 riders) and scale to 800 riders."""
    t0 = time.perf_counter()
    total_stops = 0
    total_riders = 0
    two_opt_total_km = 0.0
    ortools_total_km = 0.0
    hub_summaries: list[dict[str, Any]] = []

    for h_idx in range(12):
        inst = build_lahore_vrp_instance(
            n_customers=18,
            n_riders=2,
            hub_index=h_idx,
            seed=seed + h_idx,
            include_pdp_pairs=1,
            use_day1_data=True,
            use_road_network=False,
        )
        s_2opt = solve_two_opt(inst)
        s_or = solve_ortools_vrp(
            inst,
            first_solution="PATH_CHEAPEST_ARC",
            metaheuristic="GUIDED_LOCAL_SEARCH",
            time_limit_s=1,
            tw_penalty_per_min=0,
            global_span_coeff=0,
            solver_label=f"OR-Tools Hub {h_idx}",
        )
        total_stops += len(inst.stops) - 1
        total_riders += len(inst.vehicles)
        two_opt_total_km += s_2opt.total_km
        ortools_total_km += s_or.total_km
        hub_summaries.append(
            {
                "hub_name": inst.name,
                "two_opt_km": s_2opt.total_km,
                "ortools_km": s_or.total_km,
            }
        )

    elapsed_s = round(time.perf_counter() - t0, 2)
    km_saved = round(two_opt_total_km - ortools_total_km, 2)
    reduction_pct = round(100.0 * km_saved / max(two_opt_total_km, 1e-6), 2)
    extrapolated_800_rider_km_saved = round(km_saved * (800.0 / max(total_riders, 1)), 2)

    return {
        "hubs_count": 12,
        "total_stops": total_stops,
        "total_riders_simulated": total_riders,
        "fleet_scale_target_riders": 800,
        "two_opt_total_km": round(two_opt_total_km, 2),
        "ortools_total_km": round(ortools_total_km, 2),
        "km_saved": km_saved,
        "km_reduction_vs_2opt_pct": reduction_pct,
        "extrapolated_800_rider_km_saved": extrapolated_800_rider_km_saved,
        "solve_wall_time_s": elapsed_s,
        "hub_summaries": hub_summaries,
    }


def run_all_day3() -> dict[str, Any]:
    settings = get_settings()
    figures_dir = settings.reports_dir / "figures"
    metrics_dir = settings.reports_dir / "metrics"
    figures_dir.mkdir(parents=True, exist_ok=True)
    metrics_dir.mkdir(parents=True, exist_ok=True)

    logger.info("Running 18-parcel, 3-before-1pm, 25 kg OSM road-network scenario...")
    scenario_18 = _run_18_parcel_scenario(seed=settings.random_seed)

    # 1. Build 54-stop, 4-rider Day-1-grounded Lahore hub instance (6 PDP pairs)
    inst = build_lahore_vrp_instance(
        n_customers=54,
        n_riders=4,
        hub_index=1,
        seed=settings.random_seed,
        include_pdp_pairs=6,
        use_day1_data=True,
        use_road_network=False,
    )
    filtered_inst, deferred_queue = filter_unconfirmed_high_risk_cod(inst, risk_threshold=0.14)

    logger.info("Running baselines (Rider-Chosen, Nearest Neighbour, 2-Opt)...")
    sol_rider = solve_rider_chosen_order(filtered_inst)
    sol_nn = solve_nearest_neighbour(filtered_inst)
    sol_2opt = solve_two_opt(filtered_inst)

    logger.info("Running OR-Tools VRP search strategies (GLS vs Simulated Annealing)...")
    sol_or_gls = solve_ortools_vrp(
        filtered_inst,
        first_solution="PATH_CHEAPEST_ARC",
        metaheuristic="GUIDED_LOCAL_SEARCH",
        time_limit_s=5,
        tw_penalty_per_min=0,
        global_span_coeff=0,
        solver_label="OR-Tools (GLS)",
    )
    sol_or_sa = solve_ortools_vrp(
        filtered_inst,
        first_solution="PARALLEL_CHEAPEST_INSERTION",
        metaheuristic="SIMULATED_ANNEALING",
        time_limit_s=5,
        tw_penalty_per_min=0,
        global_span_coeff=0,
        solver_label="OR-Tools (Sim. Annealing)",
    )

    km_vs_rider_pct = round(
        100.0 * (sol_rider.total_km - sol_or_gls.total_km) / max(sol_rider.total_km, 1e-6), 2
    )
    km_vs_nn_pct = round(
        100.0 * (sol_nn.total_km - sol_or_gls.total_km) / max(sol_nn.total_km, 1e-6), 2
    )
    km_vs_2opt_pct = round(
        100.0 * (sol_2opt.total_km - sol_or_gls.total_km) / max(sol_2opt.total_km, 1e-6), 2
    )

    comparison = [
        _sol_to_dict(sol_rider),
        _sol_to_dict(sol_nn),
        _sol_to_dict(sol_2opt),
        _sol_to_dict(sol_or_gls),
        _sol_to_dict(sol_or_sa),
    ]

    logger.info("Running directional batching & rolling-horizon re-optimization...")
    rolling_res = simulate_rolling_horizon(seed=settings.random_seed, n_ticks=5, tick_minutes=5)

    logger.info("Running Cost vs On-Time vs Fairness trade-off sweep...")
    tradeoff = run_fairness_tradeoff_sweep(filtered_inst)

    logger.info("Running 12-hub citywide scaling benchmark...")
    citywide_12_hubs = _run_12_hub_citywide_benchmark(seed=settings.random_seed)

    held_labels = [d["label"] for d in deferred_queue]
    payload = {
        "instance_name": filtered_inst.name,
        "total_stops_after_cod_gate": len(filtered_inst.stops) - 1,
        "held_unconfirmed_cod_orders": held_labels,
        "deferred_cod_queue": deferred_queue,
        "pdp_pairs_count": len(filtered_inst.pickup_delivery_pairs),
        "scenario_18_parcel": scenario_18,
        "baseline_vs_ortools": comparison,
        "km_reduction_vs_rider_baseline_pct": km_vs_rider_pct,
        "km_reduction_vs_nn_pct": km_vs_nn_pct,
        "km_reduction_vs_2opt_pct": km_vs_2opt_pct,
        "target_15pct_achieved": km_vs_2opt_pct >= 15.0 or km_vs_nn_pct >= 15.0,
        "rolling_horizon": rolling_res,
        "fairness_tradeoff": tradeoff,
        "citywide_12_hub_benchmark": citywide_12_hubs,
    }
    (metrics_dir / "day3_vrp_evaluation.json").write_text(
        json.dumps(payload, indent=2), encoding="utf-8"
    )

    # Chart 1: Baseline vs OR-Tools Total Km
    cmp_df = pd.DataFrame(comparison)
    fig, ax = plt.subplots(figsize=(8.8, 4.6))
    colors = ["#7f7f7f", "#5a5e58", "#1f77b4", "#1e6b43", "#2ca02c"]
    ax.bar(cmp_df["solver"], cmp_df["total_km"], color=colors)
    ax.set_title(
        f"Day 3 VRP Distance Comparison (GLS: -{km_vs_2opt_pct}% vs 2-Opt, -{km_vs_rider_pct}% vs Rider FIFO)"
    )
    ax.set_ylabel("Total Route Distance (km)")
    plt.xticks(rotation=15, ha="right")
    fig.tight_layout()
    fig.savefig(figures_dir / "day3_vrp_baseline_comparison.png", dpi=150)
    plt.close(fig)

    # Chart 2: Trade-off Chart (Cost vs On-Time % vs Fairness Gini)
    tf_df = pd.DataFrame(tradeoff)
    fig, ax1 = plt.subplots(figsize=(8.8, 4.8))
    x = range(len(tf_df))
    ax1.bar([i - 0.15 for i in x], tf_df["total_km"], width=0.3, color="#181a18", label="Total km (Cost)")
    ax1.set_ylabel("Total Distance (km)", color="#181a18")
    ax1.set_xticks(list(x))
    ax1.set_xticklabels(tf_df["regime"])

    ax2 = ax1.twinx()
    ax2.plot(list(x), tf_df["on_time_pct"], marker="o", color="#1e6b43", linewidth=2, label="On-Time %")
    ax2.plot(
        list(x),
        [g * 100.0 for g in tf_df["workload_gini"]],
        marker="s",
        color="#c8431d",
        linewidth=2,
        linestyle="--",
        label="Workload Gini (x100)",
    )
    ax2.set_ylabel("On-Time % / Gini (x100)")
    ax1.set_title("Day 3 Trade-Off: Route Cost (km) vs On-Time SLA % vs Workload Fairness")
    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper right")
    fig.tight_layout()
    fig.savefig(figures_dir / "day3_cost_sla_fairness_tradeoff.png", dpi=150)
    plt.close(fig)

    rows_md = "\n".join(
        f"| {r['solver']} | {r['total_km']} | {r['total_time_min']} | {r['on_time_pct']}% | {r['express_on_time_pct']}% | {r['tw_violations']} | {r['capacity_violations']} | {r['workload_gini']} |"
        for r in comparison
    )
    tf_md = "\n".join(
        f"| {t['regime']} | {t['total_km']} | {t['on_time_pct']}% | {t['express_on_time_pct']}% | {t['workload_gini']} | {t['max_min_span_km']} |"
        for t in tradeoff
    )
    db_info = rolling_res["directional_batching"]

    report_md = f"""# RaftarExpress — Day 3 VRP Optimization & Trade-Off Report

## 1. Instance Summary (Day 1 Grounded + Solver-Enforced Breaks)
- **Hub**: {filtered_inst.name}
- **Active Stops (after COD confirmation queue)**: `{len(filtered_inst.stops) - 1}` (Deferred to confirmation queue: `{len(deferred_queue)}`)
- **Riders**: `{len(filtered_inst.vehicles)}` (`25 kg` capacity limit, `8h` shift + solver-enforced `30 min` Zuhr/lunch break via `SetBreakIntervalsOfVehicle`)
- **Pickup-Delivery Pairs**: `{len(filtered_inst.pickup_delivery_pairs)}`

## 2. 18-Parcel, 3 Before 1:00 PM, 25 kg Bike Limit (Lahore OSM Road Network)
- **Stops / Riders**: `{scenario_18['n_parcels']}` parcels, `{scenario_18['n_express_before_1pm']}` express before 1:00 PM, `25 kg` limit, real OSM road-network matrix (`lahore_drive.graphml`)
- **Rider-Chosen FIFO**: `{scenario_18['rider_baseline_km']} km` | **2-Opt**: `{scenario_18['two_opt_km']} km` | **OR-Tools GLS**: `{scenario_18['ortools_km']} km`
- **Reduction vs 2-Opt**: **`{scenario_18['km_reduction_vs_2opt_pct']}%`** (`{scenario_18['km_reduction_vs_rider_pct']}%` vs Rider FIFO)
- **On-Time %**: `{scenario_18['ortools_on_time_pct']}%` | **Express (<1 PM) On-Time %**: **`{scenario_18['ortools_express_on_time_pct']}%`**

## 3. Baseline vs OR-Tools Comparison (54-Stop Hub Instance)
| Solver | Total km | Total Time (min) | On-Time % | Express On-Time % | TW Violations | Cap Violations | Workload Gini |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
{rows_md}

- **Distance Reduction vs 2-Opt (Best Heuristic)**: **`{km_vs_2opt_pct}%`**
- **Distance Reduction vs Nearest Neighbour**: **`{km_vs_nn_pct}%`**
- **Distance Reduction vs Rider-Chosen FIFO**: **`{km_vs_rider_pct}%`**

## 4. 12-Hub Citywide Scaling Benchmark (216 Stops -> 800-Rider Fleet)
- **Simulated Across All 12 Lahore Hubs**: `{citywide_12_hubs['total_stops']}` stops, `{citywide_12_hubs['total_riders_simulated']}` riders in `{citywide_12_hubs['solve_wall_time_s']}s`
- **2-Opt Total**: `{citywide_12_hubs['two_opt_total_km']} km` vs **OR-Tools GLS**: `{citywide_12_hubs['ortools_total_km']} km` (**`-{citywide_12_hubs['km_reduction_vs_2opt_pct']}%`**)
- **Extrapolated 800-Rider Daily Distance Saved**: **`{citywide_12_hubs['extrapolated_800_rider_km_saved']} km/day`**

## 5. Directional Batching & Rolling-Horizon Re-Optimization
- **Directional Sectors**: `{db_info['sector_counts']}`
- **Non-Batched vs Directional-Batched Distance**: `{db_info['non_batched_km']} km` -> `{db_info['directional_batched_km']} km` (**`-{db_info['batched_km_reduction_pct']}%`**)
- **Mean Route Stability Across 5-Min Ticks**: **`{rolling_res['mean_stability_pct']}%`** (first 5 committed stops locked, 2 cancellations + 1 failed-delivery re-queue per tick)

## 6. Cost vs On-Time SLA vs Fairness Trade-Off
| Regime | Total km | On-Time % | Express On-Time % | Workload Gini | Max-Min Span (km) |
| :--- | :---: | :---: | :---: | :---: | :---: |
{tf_md}
"""
    (settings.reports_dir / "DAY3_VRP_REPORT.md").write_text(report_md, encoding="utf-8")
    logger.info(
        "Day 3 VRP evaluation complete: -%.2f%% km vs 2-Opt (-%.2f%% vs rider baseline)",
        km_vs_2opt_pct,
        km_vs_rider_pct,
    )
    return payload


if __name__ == "__main__":
    run_all_day3()
