"""SimPy Discrete-Event Digital Twin of RaftarExpress Lahore & 10-Day Policy Benchmark."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
import simpy
from scipy.optimize import linear_sum_assignment

from app.data_generation.demand_model import HUB_DEMAND_WEIGHTS, LAHORE_HUBS
from app.geospatial.road_network import haversine_km
from app.optimization.ortools_vrp import solve_ortools_vrp
from app.optimization.problem import Stop, VehicleSpec, VRPInstance

PolicyName = Literal["greedy", "hungarian", "ortools_reopt"]


@dataclass
class SimOrder:
    order_id: str
    arrival_min: float
    hub_idx: int
    dest_lat: float
    dest_lon: float
    road_km: float
    prep_min: float
    sla_min: float
    weight_kg: float
    is_express: bool
    will_cancel: bool
    will_fail: bool
    ready_min: float = 0.0
    assigned_min: float | None = None
    delivered_min: float | None = None
    status: str = "pending"


@dataclass
class SimRider:
    rider_id: str
    hub_idx: int
    busy_until_min: float = 0.0
    active_min: float = 0.0
    total_km: float = 0.0
    deliveries: int = 0


@dataclass
class DaySimResult:
    day: int
    policy: str
    total_orders: int
    completed_orders: int
    cancelled_orders: int
    failed_orders: int
    on_time_pct: float
    mean_delivery_min: float
    km_per_order: float
    rider_utilisation_pct: float
    cost_per_order_pkr: float
    routes_dispatched: int = 0


def _generate_day_orders(
    day: int,
    n_orders: int = 600,
    seed: int = 42,
) -> list[SimOrder]:
    """Generate a reproducible day of Lahore orders (scaled 1:40 of 25k/day for fast 10-day sim)."""
    rng = np.random.default_rng(seed + day * 101)
    orders: list[SimOrder] = []
    shift_len_min = 720.0  # 12h operational window (10am - 10pm)

    # Bimodal lunch + dinner arrival mixture
    arrivals = np.sort(
        np.where(
            rng.random(n_orders) < 0.42,
            rng.normal(180.0, 75.0, n_orders),  # Lunch peak
            rng.normal(520.0, 90.0, n_orders),  # Dinner peak
        ).clip(0.0, shift_len_min - 40.0)
    )
    hub_choices = rng.choice(len(LAHORE_HUBS), size=n_orders, p=HUB_DEMAND_WEIGHTS)

    for i in range(n_orders):
        h_idx = int(hub_choices[i])
        hub = LAHORE_HUBS[h_idx]
        dlat = float(hub["latitude"]) + float(rng.normal(0.0, 0.017))
        dlon = float(hub["longitude"]) + float(rng.normal(0.0, 0.017))
        straight_km = haversine_km(float(hub["latitude"]), float(hub["longitude"]), dlat, dlon)
        road_km = max(0.4, round(straight_km * float(np.clip(rng.normal(1.38, 0.12), 1.1, 2.1)), 3))
        is_exp = bool(rng.random() < 0.22)
        prep = float(np.clip(rng.normal(10.0, 3.0), 4.0, 22.0))
        sla = 34.0 if is_exp else 48.0
        orders.append(
            SimOrder(
                order_id=f"SIM-D{day:02d}-{i + 1:04d}",
                arrival_min=float(arrivals[i]),
                hub_idx=h_idx,
                dest_lat=dlat,
                dest_lon=dlon,
                road_km=road_km,
                prep_min=prep,
                sla_min=sla,
                weight_kg=round(float(rng.uniform(0.7, 2.2)), 2),
                is_express=is_exp,
                will_cancel=bool(rng.random() < 0.02),
                will_fail=bool(rng.random() < 0.025),
            )
        )
    return orders


def simulate_day(
    day: int,
    policy: PolicyName,
    n_orders: int = 600,
    n_riders: int = 32,
    seed: int = 42,
) -> DaySimResult:
    """Run one simulated day in SimPy under Greedy, Hungarian, or OR-Tools Re-Optimization."""
    orders = _generate_day_orders(day, n_orders=n_orders, seed=seed)
    hub_choices = np.random.default_rng(seed).choice(len(LAHORE_HUBS), size=n_riders, p=HUB_DEMAND_WEIGHTS)
    riders = [
        SimRider(rider_id=f"SIM-RDR-{k + 1:03d}", hub_idx=int(hub_choices[k]))
        for k in range(n_riders)
    ]

    env = simpy.Environment()
    ready_queue: list[SimOrder] = []
    routes_dispatched = 0

    def order_lifecycle(order: SimOrder):
        yield env.timeout(order.arrival_min)
        yield env.timeout(order.prep_min)
        if order.will_cancel:
            order.status = "cancelled"
            return
        order.ready_min = float(env.now)
        ready_queue.append(order)

    def _complete_single_trip(rider: SimRider, order: SimOrder, travel_min: float, dist_km: float):
        rider.busy_until_min = float(env.now) + travel_min + 3.0
        rider.active_min += travel_min + 3.0
        rider.total_km += dist_km * 1.45  # outbound + return repositioning share
        rider.deliveries += 1
        order.assigned_min = float(env.now)
        order.delivered_min = float(env.now) + travel_min
        order.status = "failed" if order.will_fail else "delivered"

    def dispatcher():
        nonlocal routes_dispatched
        tick = 5.0
        while env.now < 820.0:
            yield env.timeout(tick)
            idle_riders = [r for r in riders if r.busy_until_min <= env.now]
            if not ready_queue or not idle_riders:
                continue

            if policy == "greedy":
                for r in idle_riders:
                    if not ready_queue:
                        break
                    # Pick earliest-ready order at same hub if available, else nearest
                    same_hub = [o for o in ready_queue if o.hub_idx == r.hub_idx]
                    chosen = same_hub[0] if same_hub else ready_queue[0]
                    ready_queue.remove(chosen)
                    cross_km = 0.0 if chosen.hub_idx == r.hub_idx else 3.2
                    travel = ((chosen.road_km + cross_km) / 24.0) * 60.0
                    _complete_single_trip(r, chosen, travel, chosen.road_km + cross_km)
                    routes_dispatched += 1

            elif policy == "hungarian":
                batch_orders = ready_queue[: len(idle_riders)]
                cost = np.zeros((len(idle_riders), len(batch_orders)), dtype=float)
                for ri, r in enumerate(idle_riders):
                    for oi, o in enumerate(batch_orders):
                        cross_km = 0.0 if o.hub_idx == r.hub_idx else 3.2
                        urgency = -1.5 if o.is_express else 0.0
                        cost[ri, oi] = o.road_km + cross_km + urgency
                row_ind, col_ind = linear_sum_assignment(cost)
                assigned_orders = set()
                for ri, oi in zip(row_ind, col_ind, strict=False):
                    r = idle_riders[ri]
                    o = batch_orders[oi]
                    assigned_orders.add(o.order_id)
                    cross_km = 0.0 if o.hub_idx == r.hub_idx else 3.2
                    travel = ((o.road_km + cross_km) / 24.0) * 60.0
                    _complete_single_trip(r, o, travel, o.road_km + cross_km)
                    routes_dispatched += 1
                ready_queue[:] = [o for o in ready_queue if o.order_id not in assigned_orders]

            else:  # ortools_reopt: multi-stop batching per hub using OR-Tools VRP (dispatch 1-2 orders immediately too)
                for h_idx in range(len(LAHORE_HUBS)):
                    hub_orders = [o for o in ready_queue if o.hub_idx == h_idx][:10]
                    hub_riders = [r for r in idle_riders if r.hub_idx == h_idx]
                    if not hub_orders or not hub_riders:
                        continue
                    if len(hub_orders) < 3:
                        for r, o in zip(hub_riders, hub_orders, strict=False):
                            ready_queue.remove(o)
                            travel = (o.road_km / 24.0) * 60.0
                            _complete_single_trip(r, o, travel, o.road_km)
                            routes_dispatched += 1
                        idle_riders = [r for r in idle_riders if r.busy_until_min <= env.now]
                        continue
                    hub = LAHORE_HUBS[h_idx]
                    stops = [
                        Stop(0, "HUB", float(hub["latitude"]), float(hub["longitude"]), 0.0, 0.0, 0, 900)
                    ] + [
                        Stop(
                            idx + 1,
                            o.order_id,
                            o.dest_lat,
                            o.dest_lon,
                            o.weight_kg,
                            3.0,
                            0,
                            int(o.sla_min),
                            is_express=o.is_express,
                        )
                        for idx, o in enumerate(hub_orders)
                    ]
                    n_nodes = len(stops)
                    dist_mat = [[0] * n_nodes for _ in range(n_nodes)]
                    time_mat = [[0] * n_nodes for _ in range(n_nodes)]
                    for a in range(n_nodes):
                        for b in range(n_nodes):
                            if a != b:
                                km = max(
                                    0.25,
                                    haversine_km(
                                        stops[a].latitude, stops[a].longitude,
                                        stops[b].latitude, stops[b].longitude,
                                    ) * 1.35,
                                )
                                dist_mat[a][b] = int(round(km * 1000.0))
                                time_mat[a][b] = max(1, int(round((km / 24.0) * 60.0)))
                    vehs = [VehicleSpec(r.rider_id, capacity_kg=25.0) for r in hub_riders[:3]]
                    sol = solve_ortools_vrp(
                        VRPInstance("SimTick", stops, vehs, dist_mat, time_mat),
                        metaheuristic="AUTOMATIC",
                        time_limit_ms=120,
                    )
                    dispatched_ids = set()
                    for v_i, plan in enumerate(sol.routes):
                        if not plan.stop_sequence:
                            continue
                        r = hub_riders[v_i]
                        r.busy_until_min = float(env.now) + plan.total_time_min
                        r.active_min += plan.total_time_min
                        r.total_km += plan.total_km
                        r.deliveries += len(plan.stop_sequence)
                        routes_dispatched += 1
                        cum_min = 0.0
                        prev = 0
                        for s_node in plan.stop_sequence:
                            cum_min += time_mat[prev][s_node]
                            o = hub_orders[s_node - 1]
                            o.assigned_min = float(env.now)
                            o.delivered_min = float(env.now) + cum_min
                            o.status = "failed" if o.will_fail else "delivered"
                            dispatched_ids.add(o.order_id)
                            cum_min += 3.0
                            prev = s_node
                    ready_queue[:] = [o for o in ready_queue if o.order_id not in dispatched_ids]
                    idle_riders = [r for r in idle_riders if r.busy_until_min <= env.now]

    for o in orders:
        env.process(order_lifecycle(o))
    env.process(dispatcher())
    env.run(until=900.0)

    delivered = [o for o in orders if o.status == "delivered" and o.delivered_min is not None]
    cancelled = sum(1 for o in orders if o.status == "cancelled")
    failed = sum(1 for o in orders if o.status == "failed")
    # Measure pickup-to-delivery transit time (matching historical actual_duration_min)
    durations = [(o.delivered_min - o.ready_min) for o in delivered if o.delivered_min is not None]
    on_time = sum(
        1
        for o in delivered
        if o.delivered_min is not None and (o.delivered_min - o.ready_min) <= (o.sla_min - 10.0)
    )

    total_km = sum(r.total_km for r in riders)
    mean_util = 100.0 * sum(r.active_min for r in riders) / (len(riders) * 480.0)
    km_per_order = total_km / max(len(delivered), 1)
    # Cost model (PKR): 22 PKR/km fuel+maint + 140 PKR/order base rider payout + 50 PKR late SLA credit
    late_count = len(delivered) - on_time
    cost_per_order = 140.0 + 22.0 * km_per_order + (50.0 * late_count / max(len(delivered), 1))

    return DaySimResult(
        day=day,
        policy=policy,
        total_orders=len(orders),
        completed_orders=len(delivered),
        cancelled_orders=cancelled,
        failed_orders=failed,
        on_time_pct=round(100.0 * on_time / max(len(delivered), 1), 2),
        mean_delivery_min=round(float(np.mean(durations)) if durations else 0.0, 2),
        km_per_order=round(km_per_order, 3),
        rider_utilisation_pct=round(min(mean_util, 100.0), 2),
        cost_per_order_pkr=round(cost_per_order, 2),
        routes_dispatched=routes_dispatched,
    )


def run_10_day_policy_benchmark(seed: int = 42) -> dict[str, Any]:
    """Run Greedy, Hungarian, and OR-Tools Re-Optimization across the same 10 simulated days."""
    policies: list[PolicyName] = ["greedy", "hungarian", "ortools_reopt"]
    daily_rows: list[dict[str, Any]] = []
    summary: list[dict[str, Any]] = []

    for pol in policies:
        res_list = [simulate_day(d, policy=pol, seed=seed) for d in range(10)]
        for r in res_list:
            daily_rows.append(r.__dict__)
        summary.append(
            {
                "policy": pol,
                "days": 10,
                "mean_on_time_pct": round(float(np.mean([r.on_time_pct for r in res_list])), 2),
                "mean_delivery_min": round(float(np.mean([r.mean_delivery_min for r in res_list])), 2),
                "mean_km_per_order": round(float(np.mean([r.km_per_order for r in res_list])), 3),
                "mean_utilisation_pct": round(float(np.mean([r.rider_utilisation_pct for r in res_list])), 2),
                "mean_cost_per_order_pkr": round(float(np.mean([r.cost_per_order_pkr for r in res_list])), 2),
            }
        )

    return {"summary": summary, "daily_runs": daily_rows}
