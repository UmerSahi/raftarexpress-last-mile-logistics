"""Unit tests for Day 3 VRP baselines, OR-Tools solver, rolling horizon, and fairness."""

from __future__ import annotations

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
from app.optimization.problem import build_lahore_vrp_instance
from app.optimization.rolling_horizon import (
    batch_orders_by_direction,
    simulate_rolling_horizon,
)


def test_vrp_baselines_and_ortools_beats_15pct_target() -> None:
    inst = build_lahore_vrp_instance(n_customers=36, n_riders=3, seed=42, include_pdp_pairs=1)
    sol_rider = solve_rider_chosen_order(inst)
    sol_nn = solve_nearest_neighbour(inst)
    sol_2opt = solve_two_opt(inst)
    sol_or = solve_ortools_vrp(inst, time_limit_s=3)

    assert sol_2opt.total_km <= sol_nn.total_km + 0.01
    assert sol_or.capacity_violations == 0
    assert sol_or.unassigned_stops == 0
    reduction_pct = 100.0 * (sol_rider.total_km - sol_or.total_km) / sol_rider.total_km
    assert reduction_pct >= 15.0


def test_directional_batching_and_rolling_horizon() -> None:
    inst = build_lahore_vrp_instance(n_customers=24, n_riders=2, seed=7)
    sectors = batch_orders_by_direction(inst, n_sectors=4)
    assert sum(len(v) for v in sectors.values()) == 24

    rh = simulate_rolling_horizon(seed=42, n_ticks=3, tick_minutes=5)
    assert len(rh["rolling_horizon_ticks"]) == 3
    assert rh["mean_stability_pct"] > 0.0


def test_cod_gate_and_fairness_tradeoff() -> None:
    inst = build_lahore_vrp_instance(n_customers=24, n_riders=3, seed=42)
    filtered, _ = filter_unconfirmed_high_risk_cod(inst, risk_threshold=0.25)
    assert len(filtered.stops) <= len(inst.stops)

    sweep = run_fairness_tradeoff_sweep(filtered)
    assert len(sweep) == 4
    cost_first = sweep[0]
    fair_first = sweep[3]
    assert fair_first["workload_gini"] <= cost_first["workload_gini"] + 0.05
