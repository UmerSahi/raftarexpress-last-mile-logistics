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
    compare_directional_batching,
    simulate_rolling_horizon,
)


def test_vrp_baselines_and_ortools_beats_15pct_target() -> None:
    inst = build_lahore_vrp_instance(
        n_customers=36, n_riders=3, seed=42, include_pdp_pairs=2, use_day1_data=True
    )
    sol_rider = solve_rider_chosen_order(inst)
    sol_nn = solve_nearest_neighbour(inst)
    sol_2opt = solve_two_opt(inst)
    sol_or = solve_ortools_vrp(inst, time_limit_s=3, tw_penalty_per_min=0)

    assert sol_2opt.total_km <= sol_nn.total_km + 0.01
    assert sol_or.capacity_violations == 0
    assert sol_or.unassigned_stops == 0
    assert 0.0 <= sol_or.express_on_time_pct <= 100.0
    reduction_pct = 100.0 * (sol_rider.total_km - sol_or.total_km) / sol_rider.total_km
    assert reduction_pct >= 15.0


def test_directional_batching_and_rolling_horizon() -> None:
    inst = build_lahore_vrp_instance(n_customers=24, n_riders=2, seed=7)
    sectors = batch_orders_by_direction(inst, n_sectors=4)
    assert sum(len(v) for v in sectors.values()) == 24

    batch_cmp = compare_directional_batching(inst)
    assert batch_cmp["non_batched_km"] > 0.0
    assert batch_cmp["directional_batched_km"] <= batch_cmp["non_batched_km"] + 0.01

    rh = simulate_rolling_horizon(seed=42, n_ticks=4, tick_minutes=5)
    assert len(rh["rolling_horizon_ticks"]) == 4
    assert "directional_batching" in rh
    assert rh["mean_stability_pct"] >= 75.0


def test_cod_gate_and_fairness_tradeoff() -> None:
    inst = build_lahore_vrp_instance(n_customers=24, n_riders=3, seed=42)
    filtered, deferred = filter_unconfirmed_high_risk_cod(inst, risk_threshold=0.14)
    assert len(filtered.stops) <= len(inst.stops)
    for item in deferred:
        assert "label" in item and "cod_risk_score" in item and "action" in item

    sweep = run_fairness_tradeoff_sweep(filtered)
    assert len(sweep) == 4
    for row in sweep:
        assert "express_on_time_pct" in row
    cost_first = sweep[0]
    fair_first = sweep[3]
    assert fair_first["workload_gini"] <= cost_first["workload_gini"] + 0.05


def test_18_parcel_osm_road_network_scenario() -> None:
    inst = build_lahore_vrp_instance(
        n_customers=18,
        n_riders=1,
        hub_index=1,
        seed=42,
        include_pdp_pairs=2,
        use_day1_data=True,
        use_road_network=True,
    )
    assert len(inst.stops) == 19
    assert len(inst.vehicles) == 1
    assert inst.vehicles[0].capacity_kg == 25.0
    sol = solve_ortools_vrp(inst, time_limit_s=2, tw_penalty_per_min=150)
    assert sol.capacity_violations == 0
    assert sol.unassigned_stops == 0
