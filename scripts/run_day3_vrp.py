"""Execute Day 3 VRP benchmarks, rolling-horizon simulation, and fairness trade-off analysis."""

from __future__ import annotations

import json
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
        "tw_violations": sol.tw_violations,
        "capacity_violations": sol.capacity_violations,
        "workload_gini": sol.workload_gini,
        "max_min_span_km": sol.max_min_span_km,
        "unassigned_stops": sol.unassigned_stops,
    }


def run_all_day3() -> dict[str, Any]:
    settings = get_settings()
    figures_dir = settings.reports_dir / "figures"
    metrics_dir = settings.reports_dir / "metrics"
    figures_dir.mkdir(parents=True, exist_ok=True)
    metrics_dir.mkdir(parents=True, exist_ok=True)

    # 1. Build 54-stop, 4-rider Lahore hub instance (18 parcels/rider scale, 25 kg limit, 1pm express TW, 2 PDP pairs)
    inst = build_lahore_vrp_instance(
        n_customers=54,
        n_riders=4,
        hub_index=1,
        seed=settings.random_seed,
        include_pdp_pairs=2,
    )
    filtered_inst, held_cod = filter_unconfirmed_high_risk_cod(inst, risk_threshold=0.25)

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
        solver_label="OR-Tools (GLS)",
    )
    sol_or_sa = solve_ortools_vrp(
        filtered_inst,
        first_solution="PARALLEL_CHEAPEST_INSERTION",
        metaheuristic="SIMULATED_ANNEALING",
        time_limit_s=5,
        solver_label="OR-Tools (Sim. Annealing)",
    )

    km_vs_rider_pct = round(
        100.0 * (sol_rider.total_km - sol_or_gls.total_km) / max(sol_rider.total_km, 1e-6), 2
    )
    km_vs_nn_pct = round(
        100.0 * (sol_nn.total_km - sol_or_gls.total_km) / max(sol_nn.total_km, 1e-6), 2
    )

    comparison = [
        _sol_to_dict(sol_rider),
        _sol_to_dict(sol_nn),
        _sol_to_dict(sol_2opt),
        _sol_to_dict(sol_or_gls),
        _sol_to_dict(sol_or_sa),
    ]

    logger.info("Running rolling-horizon re-optimization & directional batching...")
    rolling_res = simulate_rolling_horizon(seed=settings.random_seed, n_ticks=5, tick_minutes=5)

    logger.info("Running Cost vs On-Time vs Fairness trade-off sweep...")
    tradeoff = run_fairness_tradeoff_sweep(filtered_inst)

    payload = {
        "instance_name": filtered_inst.name,
        "total_stops_after_cod_gate": len(filtered_inst.stops) - 1,
        "held_unconfirmed_cod_orders": held_cod,
        "pdp_pairs_count": len(filtered_inst.pickup_delivery_pairs),
        "baseline_vs_ortools": comparison,
        "km_reduction_vs_rider_baseline_pct": km_vs_rider_pct,
        "km_reduction_vs_nn_pct": km_vs_nn_pct,
        "target_15pct_achieved": km_vs_rider_pct >= 15.0,
        "rolling_horizon": rolling_res,
        "fairness_tradeoff": tradeoff,
    }
    (metrics_dir / "day3_vrp_evaluation.json").write_text(
        json.dumps(payload, indent=2), encoding="utf-8"
    )

    # Chart 1: Baseline vs OR-Tools Total Km
    cmp_df = pd.DataFrame(comparison)
    fig, ax = plt.subplots(figsize=(8.5, 4.5))
    colors = ["#7f7f7f", "#5a5e58", "#1f77b4", "#1e6b43", "#2ca02c"]
    ax.bar(cmp_df["solver"], cmp_df["total_km"], color=colors)
    ax.set_title(f"Day 3 VRP Distance Comparison (OR-Tools GLS: -{km_vs_rider_pct}% vs Rider Baseline)")
    ax.set_ylabel("Total Route Distance (km)")
    plt.xticks(rotation=15, ha="right")
    fig.tight_layout()
    fig.savefig(figures_dir / "day3_vrp_baseline_comparison.png", dpi=150)
    plt.close(fig)

    # Chart 2: Trade-off Chart (Cost vs On-Time % vs Fairness Gini)
    tf_df = pd.DataFrame(tradeoff)
    fig, ax1 = plt.subplots(figsize=(8.5, 4.8))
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
        f"| {r['solver']} | {r['total_km']} | {r['total_time_min']} | {r['on_time_pct']}% | {r['tw_violations']} | {r['capacity_violations']} | {r['workload_gini']} |"
        for r in comparison
    )
    tf_md = "\n".join(
        f"| {t['regime']} | {t['total_km']} | {t['on_time_pct']}% | {t['workload_gini']} | {t['max_min_span_km']} |"
        for t in tradeoff
    )

    report_md = f"""# RaftarExpress — Day 3 VRP Optimization & Trade-Off Report

## 1. Instance Summary
- **Hub**: {filtered_inst.name}
- **Active Stops (after COD confirmation gate)**: `{len(filtered_inst.stops) - 1}` (Held unconfirmed high-risk COD: `{len(held_cod)}`)
- **Riders**: `{len(filtered_inst.vehicles)}` (`25 kg` capacity limit, `8h` shift + `30 min` Zuhr/lunch break)
- **Pickup-Delivery Pairs**: `{len(filtered_inst.pickup_delivery_pairs)}`

## 2. Baseline vs OR-Tools Comparison
| Solver | Total km | Total Time (min) | On-Time % | TW Violations | Cap Violations | Workload Gini |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
{rows_md}

- **Distance Reduction vs Rider-Chosen Baseline**: **`{km_vs_rider_pct}%`** (Target >= 15%: **{'ACHIEVED' if km_vs_rider_pct >= 15.0 else 'NOT MET'}**)
- **Distance Reduction vs Nearest Neighbour**: **`{km_vs_nn_pct}%`**

## 3. Directional Batching & Rolling-Horizon Re-Optimization
- **Directional Sectors**: `{rolling_res['directional_sector_counts']}`
- **Mean Route Stability Across 5-Min Ticks**: **`{rolling_res['mean_stability_pct']}%`** (in-flight stops locked)

## 4. Cost vs On-Time SLA vs Fairness Trade-Off
| Regime | Total km | On-Time % | Workload Gini | Max-Min Span (km) |
| :--- | :---: | :---: | :---: | :---: |
{tf_md}
"""
    (settings.reports_dir / "DAY3_VRP_REPORT.md").write_text(report_md, encoding="utf-8")
    logger.info("Day 3 VRP evaluation complete: -%.2f%% km vs rider baseline", km_vs_rider_pct)
    return payload


if __name__ == "__main__":
    run_all_day3()
