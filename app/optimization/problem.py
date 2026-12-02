"""VRP problem data structures and Lahore instance builder."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from app.data_generation.demand_model import LAHORE_HUBS
from app.geospatial.road_network import haversine_km


@dataclass(frozen=True)
class Stop:
    """A single VRP node (depot=0, customer delivery, or pickup)."""

    stop_id: int
    label: str
    latitude: float
    longitude: float
    weight_kg: float  # >0 for delivery/pickup demand, 0 for depot
    service_min: float
    tw_start_min: int  # minutes from shift start (e.g., 0 = 09:00 AM)
    tw_end_min: int    # e.g., 240 = 1:00 PM
    is_express: bool = False
    cod_risk_score: float = 0.0
    cod_confirmed: bool = True
    pickup_pair_id: int | None = None  # if this is a dropoff paired with a pickup stop_id


@dataclass(frozen=True)
class VehicleSpec:
    """Motorcycle/rider specification."""

    vehicle_id: str
    capacity_kg: float = 25.0
    shift_start_min: int = 0     # 09:00 AM
    shift_end_min: int = 480     # 05:00 PM (8h shift)
    has_prayer_break: bool = True
    break_start_min: int = 240   # 01:00 PM
    break_duration_min: int = 30


@dataclass
class VRPInstance:
    """Complete VRP instance with distance (m) and travel-time (min) matrices."""

    name: str
    stops: list[Stop]
    vehicles: list[VehicleSpec]
    distance_m_matrix: list[list[int]]
    time_min_matrix: list[list[int]]
    pickup_delivery_pairs: list[tuple[int, int]] = field(default_factory=list)


@dataclass
class RoutePlan:
    """Single rider's planned route."""

    vehicle_id: str
    stop_sequence: list[int]  # excluding depot 0 at start/end
    total_km: float
    total_time_min: float
    total_load_kg: float
    on_time_stops: int
    total_stops: int
    tw_violations: int


@dataclass
class VRPSolution:
    """Evaluated solution across all riders."""

    solver_name: str
    routes: list[RoutePlan]
    total_km: float
    total_time_min: float
    on_time_pct: float
    tw_violations: int
    capacity_violations: int
    workload_gini: float
    max_min_span_km: float
    unassigned_stops: int = 0


def compute_gini(values: list[float]) -> float:
    """Compute Gini coefficient in [0, 1] for workload fairness (0 = perfectly equal)."""
    arr = np.asarray(values, dtype=float)
    if len(arr) == 0 or np.sum(arr) == 0:
        return 0.0
    arr = np.sort(arr)
    n = len(arr)
    idx = np.arange(1, n + 1)
    return round(float((2.0 * np.sum(idx * arr)) / (n * np.sum(arr)) - (n + 1) / n), 4)


def evaluate_routes(
    instance: VRPInstance,
    raw_routes: list[list[int]],
    solver_name: str,
) -> VRPSolution:
    """Evaluate a list of per-vehicle stop sequences on distance, time, SLA, capacity, and fairness."""
    plans: list[RoutePlan] = []
    visited: set[int] = set()
    cap_violations = 0
    total_tw_violations = 0
    total_on_time = 0
    total_served = 0

    for v_idx, seq in enumerate(raw_routes):
        veh = instance.vehicles[v_idx]
        if not seq:
            plans.append(RoutePlan(veh.vehicle_id, [], 0.0, 0.0, 0.0, 0, 0, 0))
            continue

        dist_m = 0
        cur_time = float(veh.shift_start_min)
        load_kg = 0.0
        on_time = 0
        tw_viol = 0
        prev = 0
        break_taken = False

        for node in seq:
            visited.add(node)
            stop = instance.stops[node]
            dist_m += instance.distance_m_matrix[prev][node]
            cur_time += instance.time_min_matrix[prev][node]

            if veh.has_prayer_break and not break_taken and cur_time >= veh.break_start_min:
                cur_time += veh.break_duration_min
                break_taken = True

            if cur_time < stop.tw_start_min:
                cur_time = float(stop.tw_start_min)
            if cur_time <= stop.tw_end_min:
                on_time += 1
            else:
                tw_viol += 1

            cur_time += stop.service_min
            load_kg += max(0.0, stop.weight_kg)
            prev = node

        dist_m += instance.distance_m_matrix[prev][0]
        cur_time += instance.time_min_matrix[prev][0]
        if load_kg > veh.capacity_kg + 1e-6:
            cap_violations += 1

        total_tw_violations += tw_viol
        total_on_time += on_time
        total_served += len(seq)

        plans.append(
            RoutePlan(
                vehicle_id=veh.vehicle_id,
                stop_sequence=list(seq),
                total_km=round(dist_m / 1000.0, 2),
                total_time_min=round(cur_time - veh.shift_start_min, 1),
                total_load_kg=round(load_kg, 2),
                on_time_stops=on_time,
                total_stops=len(seq),
                tw_violations=tw_viol,
            )
        )

    total_km = round(sum(p.total_km for p in plans), 2)
    total_time = round(sum(p.total_time_min for p in plans), 1)
    on_time_pct = round(100.0 * total_on_time / max(total_served, 1), 2)
    km_list = [p.total_km for p in plans if p.total_stops > 0]
    span_km = round((max(km_list) - min(km_list)), 2) if len(km_list) > 1 else 0.0
    unassigned = (len(instance.stops) - 1) - len(visited)

    return VRPSolution(
        solver_name=solver_name,
        routes=plans,
        total_km=total_km,
        total_time_min=total_time,
        on_time_pct=on_time_pct,
        tw_violations=total_tw_violations,
        capacity_violations=cap_violations,
        workload_gini=compute_gini([p.total_km for p in plans]),
        max_min_span_km=span_km,
        unassigned_stops=max(0, unassigned),
    )


def build_lahore_vrp_instance(
    n_customers: int = 54,
    n_riders: int = 4,
    hub_index: int = 1,  # Gulberg III Hub
    seed: int = 42,
    include_pdp_pairs: int = 2,
) -> VRPInstance:
    """Build a realistic Lahore hub VRP instance (18 parcels/rider scale, 25kg limit, 1pm windows)."""
    rng = np.random.default_rng(seed)
    hub = LAHORE_HUBS[hub_index]
    depot = Stop(
        stop_id=0,
        label=str(hub["hub_name"]),
        latitude=float(hub["latitude"]),
        longitude=float(hub["longitude"]),
        weight_kg=0.0,
        service_min=0.0,
        tw_start_min=0,
        tw_end_min=480,
    )

    stops: list[Stop] = [depot]
    pdp_pairs: list[tuple[int, int]] = []

    for i in range(1, n_customers + 1):
        lat = round(float(hub["latitude"]) + float(rng.normal(0.0, 0.022)), 6)
        lon = round(float(hub["longitude"]) + float(rng.normal(0.0, 0.022)), 6)
        weight = round(float(rng.uniform(0.6, 2.2)), 2)
        is_express = i <= max(3, n_customers // 5)
        tw_end = 110 if is_express else 360  # 110 min express deadline vs 6h standard
        cod_risk = round(float(rng.beta(1.5, 14.0)), 3)
        is_pdp_node = i > n_customers - 2 * include_pdp_pairs
        stops.append(
            Stop(
                stop_id=i,
                label=f"ORD-{i:03d}",
                latitude=lat,
                longitude=lon,
                weight_kg=weight,
                service_min=3.0,
                tw_start_min=0,
                tw_end_min=tw_end,
                is_express=is_express,
                cod_risk_score=cod_risk,
                cod_confirmed=True if is_pdp_node else (cod_risk < 0.25),
            )
        )

    # Create pickup-delivery pairs among non-express stops
    for p_idx in range(include_pdp_pairs):
        p_node = n_customers - 2 * p_idx - 1
        d_node = n_customers - 2 * p_idx
        if p_node > 1 and d_node > p_node:
            pdp_pairs.append((p_node, d_node))

    # Build road-detour-adjusted distance (m) & travel-time (min) matrices
    n_nodes = len(stops)
    dist_mat = [[0] * n_nodes for _ in range(n_nodes)]
    time_mat = [[0] * n_nodes for _ in range(n_nodes)]

    for i in range(n_nodes):
        for j in range(n_nodes):
            if i == j:
                continue
            straight = haversine_km(
                stops[i].latitude, stops[i].longitude, stops[j].latitude, stops[j].longitude
            )
            # Lahore road detour factor ~1.35 + slight directional asymmetry
            detour = 1.35 + 0.08 * math.sin(i * 0.7 + j * 0.3)
            road_km = max(0.25, straight * detour)
            dist_mat[i][j] = int(round(road_km * 1000.0))
            # 24 km/h average Lahore urban motorcycle speed
            time_mat[i][j] = max(1, int(round((road_km / 24.0) * 60.0)))

    vehicles = [
        VehicleSpec(vehicle_id=f"RDR-{k + 1:03d}", capacity_kg=25.0)
        for k in range(n_riders)
    ]
    return VRPInstance(
        name=f"Lahore-{hub['area_name']}-{n_customers}stops-{n_riders}riders",
        stops=stops,
        vehicles=vehicles,
        distance_m_matrix=dist_mat,
        time_min_matrix=time_mat,
        pickup_delivery_pairs=pdp_pairs,
    )
