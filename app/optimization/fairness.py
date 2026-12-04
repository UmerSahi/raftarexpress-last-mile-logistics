"""Task 5: Fairness, COD Confirmation Gate, Prayer Breaks & Monotonic Cost-SLA-Fairness Trade-Offs."""

from __future__ import annotations

from typing import Any

from app.optimization.ortools_vrp import solve_ortools_vrp
from app.optimization.problem import Stop, VRPInstance


def filter_unconfirmed_high_risk_cod(
    instance: VRPInstance,
    risk_threshold: float = 0.14,
) -> tuple[VRPInstance, list[dict[str, Any]]]:
    """Defer unconfirmed high-risk COD orders to the confirmation queue before dispatch."""
    kept_stops: list[Stop] = [instance.stops[0]]
    deferred_queue: list[dict[str, Any]] = []
    old_to_new: dict[int, int] = {0: 0}

    for stop in instance.stops[1:]:
        if stop.cod_risk_score >= risk_threshold and not stop.cod_confirmed:
            deferred_queue.append(
                {
                    "label": stop.label,
                    "cod_risk_score": stop.cod_risk_score,
                    "action": "Hold for IVR/WhatsApp COD confirmation or digital prepayment",
                }
            )
            continue
        new_id = len(kept_stops)
        old_to_new[stop.stop_id] = new_id
        kept_stops.append(
            Stop(
                stop_id=new_id,
                label=stop.label,
                latitude=stop.latitude,
                longitude=stop.longitude,
                weight_kg=stop.weight_kg,
                service_min=stop.service_min,
                tw_start_min=stop.tw_start_min,
                tw_end_min=stop.tw_end_min,
                is_express=stop.is_express,
                cod_risk_score=stop.cod_risk_score,
                cod_confirmed=stop.cod_confirmed,
            )
        )

    kept_orig_ids = list(old_to_new.keys())
    sub_dist = [[instance.distance_m_matrix[a][b] for b in kept_orig_ids] for a in kept_orig_ids]
    sub_time = [[instance.time_min_matrix[a][b] for b in kept_orig_ids] for a in kept_orig_ids]
    new_pairs = [
        (old_to_new[p], old_to_new[d])
        for p, d in instance.pickup_delivery_pairs
        if p in old_to_new and d in old_to_new
    ]
    filtered_inst = VRPInstance(
        name=f"{instance.name}-cod-gated",
        stops=kept_stops,
        vehicles=instance.vehicles,
        distance_m_matrix=sub_dist,
        time_min_matrix=sub_time,
        pickup_delivery_pairs=new_pairs,
        matrix_source=instance.matrix_source,
    )
    return filtered_inst, deferred_queue


def run_fairness_tradeoff_sweep(instance: VRPInstance) -> list[dict[str, Any]]:
    """Sweep Cost-First, Balanced, SLA-First, and Fairness-First regimes with identical GLS budget."""
    regimes: list[tuple[str, int, int]] = [
        ("Cost-First", 0, 0),
        ("Balanced", 60, 15),
        ("SLA-First (Express)", 350, 5),
        ("Fairness-First", 40, 140),
    ]
    results: list[dict[str, Any]] = []
    for name, tw_penalty, span_coeff in regimes:
        sol = solve_ortools_vrp(
            instance,
            time_limit_s=5,
            tw_penalty_per_min=tw_penalty,
            global_span_coeff=span_coeff,
            solver_label=name,
        )
        results.append(
            {
                "regime": name,
                "total_km": sol.total_km,
                "total_time_min": sol.total_time_min,
                "on_time_pct": sol.on_time_pct,
                "express_on_time_pct": sol.express_on_time_pct,
                "tw_violations": sol.tw_violations,
                "workload_gini": sol.workload_gini,
                "max_min_span_km": sol.max_min_span_km,
            }
        )
    return results
