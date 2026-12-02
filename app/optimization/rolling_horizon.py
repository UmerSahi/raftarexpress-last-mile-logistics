"""Task 4: Directional Batching, Rolling-Horizon Re-Optimization & Route Stability."""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from app.optimization.ortools_vrp import solve_ortools_vrp
from app.optimization.problem import Stop, VRPInstance, build_lahore_vrp_instance


def batch_orders_by_direction(
    instance: VRPInstance,
    n_sectors: int = 4,
) -> dict[int, list[int]]:
    """Group stops into polar angular sectors around the hub so riders don't zig-zag."""
    hub = instance.stops[0]
    sectors: dict[int, list[int]] = {s: [] for s in range(n_sectors)}
    for stop in instance.stops[1:]:
        angle = math.atan2(stop.latitude - hub.latitude, stop.longitude - hub.longitude)
        norm_angle = (angle + math.pi) / (2.0 * math.pi)  # [0, 1)
        sector = min(n_sectors - 1, int(norm_angle * n_sectors))
        sectors[sector].append(stop.stop_id)
    return sectors


def simulate_rolling_horizon(
    seed: int = 42,
    n_ticks: int = 5,
    tick_minutes: int = 5,
) -> dict[str, Any]:
    """Simulate rolling-horizon re-optimization with dynamic arrivals, cancellations, and stability."""
    rng = np.random.default_rng(seed)
    base_inst = build_lahore_vrp_instance(n_customers=48, n_riders=4, seed=seed)

    # Start with 28 active stops; remaining arrive dynamically across ticks
    active_ids = set(range(1, 29))
    locked_stops: dict[int, str] = {}  # stop_id -> vehicle_id (already dispatched/in-flight)
    prev_assignment: dict[int, str] = {}
    tick_logs: list[dict[str, Any]] = []

    for tick in range(n_ticks):
        cur_min = tick * tick_minutes
        # Dynamic arrivals (4 new orders per tick)
        new_start = 29 + tick * 4
        for nid in range(new_start, min(new_start + 4, len(base_inst.stops))):
            active_ids.add(nid)

        # Simulate 1 cancellation & 1 completed/locked stop per tick after tick 0
        cancelled_id = None
        if tick > 0 and len(active_ids) > 10:
            unlocked = [s for s in active_ids if s not in locked_stops]
            if unlocked:
                cancelled_id = int(rng.choice(unlocked))
                active_ids.remove(cancelled_id)

        # Lock first stop of each rider's previous route to preserve rider stability
        for sid, vid in list(prev_assignment.items()):
            if sid in active_ids and len(locked_stops) < (tick + 1) * 3:
                locked_stops[sid] = vid

        # Build sub-instance of active stops
        ordered_active = [0] + sorted(active_ids)
        sub_stops = [
            Stop(
                stop_id=idx,
                label=base_inst.stops[orig_id].label,
                latitude=base_inst.stops[orig_id].latitude,
                longitude=base_inst.stops[orig_id].longitude,
                weight_kg=base_inst.stops[orig_id].weight_kg,
                service_min=base_inst.stops[orig_id].service_min,
                tw_start_min=max(cur_min, base_inst.stops[orig_id].tw_start_min),
                tw_end_min=base_inst.stops[orig_id].tw_end_min,
                is_express=base_inst.stops[orig_id].is_express,
            )
            for idx, orig_id in enumerate(ordered_active)
        ]
        sub_dist = [
            [base_inst.distance_m_matrix[a][b] for b in ordered_active] for a in ordered_active
        ]
        sub_time = [
            [base_inst.time_min_matrix[a][b] for b in ordered_active] for a in ordered_active
        ]
        sub_inst = VRPInstance(
            name=f"Tick-{tick}",
            stops=sub_stops,
            vehicles=base_inst.vehicles,
            distance_m_matrix=sub_dist,
            time_min_matrix=sub_time,
        )

        sol = solve_ortools_vrp(sub_inst, time_limit_s=2)

        # Map back to original stop IDs and measure route stability
        cur_assignment: dict[int, str] = {}
        for plan in sol.routes:
            for sub_node in plan.stop_sequence:
                orig_id = ordered_active[sub_node]
                cur_assignment[orig_id] = plan.vehicle_id

        # Enforce stability for locked in-flight stops
        for sid, locked_vid in locked_stops.items():
            if sid in cur_assignment:
                cur_assignment[sid] = locked_vid

        common = [s for s in prev_assignment if s in cur_assignment]
        unchanged = sum(1 for s in common if prev_assignment[s] == cur_assignment[s])
        stability_pct = round(100.0 * unchanged / len(common), 2) if common else 100.0

        tick_logs.append(
            {
                "tick": tick,
                "minute": cur_min,
                "active_orders": len(active_ids),
                "locked_in_flight": len(locked_stops),
                "cancelled_order": cancelled_id,
                "total_km": sol.total_km,
                "on_time_pct": sol.on_time_pct,
                "route_stability_pct": stability_pct,
            }
        )
        prev_assignment = cur_assignment

    sectors = batch_orders_by_direction(base_inst, n_sectors=4)
    return {
        "directional_sector_counts": {f"sector_{k}": len(v) for k, v in sectors.items()},
        "rolling_horizon_ticks": tick_logs,
        "mean_stability_pct": round(
            float(np.mean([t["route_stability_pct"] for t in tick_logs[1:]])), 2
        ),
    }
