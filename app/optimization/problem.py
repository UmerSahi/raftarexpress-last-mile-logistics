"""VRP problem data structures and real-data Lahore instance builders."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from app.core.config import get_settings
from app.data_generation.demand_model import LAHORE_HUBS
from app.geospatial.road_network import haversine_km


@dataclass(frozen=True)
class Stop:
    """A single VRP node (depot=0, customer delivery, or pickup)."""

    stop_id: int
    label: str
    latitude: float
    longitude: float
    weight_kg: float
    service_min: float
    tw_start_min: int
    tw_end_min: int
    is_express: bool = False
    cod_risk_score: float = 0.0
    cod_confirmed: bool = True
    pickup_pair_id: int | None = None


@dataclass(frozen=True)
class VehicleSpec:
    """Motorcycle/rider specification."""

    vehicle_id: str
    capacity_kg: float = 25.0
    shift_start_min: int = 0
    shift_end_min: int = 480
    has_prayer_break: bool = True
    break_start_min: int = 240  # 1:00 PM Zuhr/lunch break
    break_duration_min: int = 30


@dataclass
class VRPInstance:
    """Complete VRP instance with road distance (m) and travel-time (min) matrices."""

    name: str
    stops: list[Stop]
    vehicles: list[VehicleSpec]
    distance_m_matrix: list[list[int]]
    time_min_matrix: list[list[int]]
    pickup_delivery_pairs: list[tuple[int, int]] = field(default_factory=list)
    matrix_source: str = "lahore_road_network"


@dataclass
class RoutePlan:
    """Single rider's planned route."""

    vehicle_id: str
    stop_sequence: list[int]
    total_km: float
    total_time_min: float
    total_load_kg: float
    on_time_stops: int
    total_stops: int
    tw_violations: int
    express_on_time: int = 0
    express_total: int = 0


@dataclass
class VRPSolution:
    """Evaluated solution across all riders."""

    solver_name: str
    routes: list[RoutePlan]
    total_km: float
    total_time_min: float
    on_time_pct: float
    express_on_time_pct: float
    tw_violations: int
    capacity_violations: int
    workload_gini: float
    max_min_span_km: float
    unassigned_stops: int = 0


def compute_gini(values: list[float]) -> float:
    """Compute Gini coefficient in [0, 1] for workload fairness."""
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
    """Evaluate per-vehicle stop sequences on distance, time, overall & express SLA, capacity, fairness."""
    plans: list[RoutePlan] = []
    visited: set[int] = set()
    cap_violations = 0
    total_tw_violations = 0
    total_on_time = 0
    total_served = 0
    exp_on_time = 0
    exp_total = 0

    for v_idx, seq in enumerate(raw_routes):
        veh = instance.vehicles[v_idx]
        if not seq:
            plans.append(RoutePlan(veh.vehicle_id, [], 0.0, 0.0, 0.0, 0, 0, 0, 0, 0))
            continue

        dist_m = 0
        cur_time = float(veh.shift_start_min)
        load_kg = 0.0
        on_time = 0
        tw_viol = 0
        v_exp_ok = 0
        v_exp_tot = 0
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
            is_ok = cur_time <= stop.tw_end_min
            if is_ok:
                on_time += 1
            else:
                tw_viol += 1

            if stop.is_express:
                v_exp_tot += 1
                if is_ok:
                    v_exp_ok += 1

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
        exp_on_time += v_exp_ok
        exp_total += v_exp_tot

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
                express_on_time=v_exp_ok,
                express_total=v_exp_tot,
            )
        )

    total_km = round(sum(p.total_km for p in plans), 2)
    total_time = round(sum(p.total_time_min for p in plans), 1)
    on_time_pct = round(100.0 * total_on_time / max(total_served, 1), 2)
    exp_pct = round(100.0 * exp_on_time / max(exp_total, 1), 2) if exp_total > 0 else 100.0
    km_list = [p.total_km for p in plans if p.total_stops > 0]
    span_km = round((max(km_list) - min(km_list)), 2) if len(km_list) > 1 else 0.0
    unassigned = (len(instance.stops) - 1) - len(visited)

    return VRPSolution(
        solver_name=solver_name,
        routes=plans,
        total_km=total_km,
        total_time_min=total_time,
        on_time_pct=on_time_pct,
        express_on_time_pct=exp_pct,
        tw_violations=total_tw_violations,
        capacity_violations=cap_violations,
        workload_gini=compute_gini([p.total_km for p in plans]),
        max_min_span_km=span_km,
        unassigned_stops=max(0, unassigned),
    )


def _compute_road_matrices(
    stops: list[Stop],
    use_road_network: bool = True,
) -> tuple[list[list[int]], list[list[int]], str]:
    """Compute distance (m) & time (min) matrices using real Lahore road network when available."""
    n_nodes = len(stops)
    dist_mat = [[0] * n_nodes for _ in range(n_nodes)]
    time_mat = [[0] * n_nodes for _ in range(n_nodes)]
    pts = [(s.latitude, s.longitude) for s in stops]

    if use_road_network and n_nodes <= 30:
        try:
            from app.geospatial.routing_engine import NetworkXRoutingBackend, RoutingEngine

            engine = RoutingEngine(backend=NetworkXRoutingBackend())
            mat = engine.matrix(pts, pts)
            for i in range(n_nodes):
                for j in range(n_nodes):
                    if i == j:
                        continue
                    dm = mat.distances_m[i][j]
                    ds = mat.durations_s[i][j]
                    if dm is not None and ds is not None:
                        dist_mat[i][j] = max(100, int(round(dm)))
                        time_mat[i][j] = max(1, int(round(ds / 60.0)))
                    else:
                        straight = haversine_km(pts[i][0], pts[i][1], pts[j][0], pts[j][1])
                        dist_mat[i][j] = int(round(max(0.25, straight * 1.45) * 1000.0))
                        time_mat[i][j] = max(1, int(round((dist_mat[i][j] / 1000.0) / 24.0 * 60.0)))
            return dist_mat, time_mat, "lahore_osm_network"
        except Exception:
            pass

    for i in range(n_nodes):
        for j in range(n_nodes):
            if i == j:
                continue
            straight = haversine_km(pts[i][0], pts[i][1], pts[j][0], pts[j][1])
            detour = 1.42 + 0.12 * math.sin(i * 0.7 + j * 0.3)
            road_km = max(0.25, straight * detour)
            dist_mat[i][j] = int(round(road_km * 1000.0))
            time_mat[i][j] = max(1, int(round((road_km / 24.0) * 60.0)))
    return dist_mat, time_mat, "lahore_detour_model"


def _observable_cod_risk(order_value_pkr: float, dist_km: float, hour: int) -> float:
    norm_val = min(max((order_value_pkr - 2200.0) / 2500.0, -1.0), 2.5)
    delay_proxy = max(0.0, (dist_km * 2.4 - 10.0) / 8.0)
    late_night = 0.55 if (hour >= 20 or hour <= 5) else 0.0
    logit = -2.25 + 0.55 * norm_val + 0.55 * delay_proxy + late_night
    return round(1.0 / (1.0 + math.exp(-logit)), 3)


def build_lahore_vrp_instance(
    n_customers: int = 54,
    n_riders: int = 4,
    hub_index: int = 1,
    seed: int = 42,
    include_pdp_pairs: int = 6,
    use_day1_data: bool = True,
    use_road_network: bool = False,
) -> VRPInstance:
    """Build a Lahore VRP instance grounded in Day 1 hubs/orders/riders & road matrices."""
    rng = np.random.default_rng(seed)
    settings = get_settings()
    hub = LAHORE_HUBS[hub_index]
    hub_id = str(hub["hub_id"])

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

    day1_orders_path = settings.synthetic_dir / "orders_batches" / "orders_day_00.parquet"
    day1_riders_path = settings.synthetic_dir / "riders.parquet"

    if use_day1_data and day1_orders_path.exists():
        df_o = pd.read_parquet(
            day1_orders_path,
            columns=["order_id", "dest_latitude", "dest_longitude", "hub_id", "order_value_pkr", "payment_method", "order_timestamp"],
        )
        df_hub = df_o[df_o["hub_id"] == hub_id].head(n_customers)
        if len(df_hub) < n_customers:
            df_hub = df_o.head(n_customers)

        df_hub = df_hub.reset_index(drop=True)
        for idx, row in df_hub.iterrows():
            i = int(idx) + 1
            lat = float(row["dest_latitude"])
            lon = float(row["dest_longitude"])
            val_pkr = float(row["order_value_pkr"])
            hr = pd.to_datetime(row["order_timestamp"]).hour
            is_exp = i <= max(3, n_customers // 5)
            tw_end = 90 if is_exp else (150 + (i % 4) * 35)
            dist_est = haversine_km(depot.latitude, depot.longitude, lat, lon) * 1.4
            risk = _observable_cod_risk(val_pkr, dist_est, hr) if row["payment_method"] == "COD" else 0.0
            is_pdp = i > n_customers - 2 * include_pdp_pairs
            wt = round(float(rng.uniform(0.6, 1.75)), 2) if n_riders == 1 else round(float(rng.uniform(0.7, 2.0)), 2)
            stops.append(
                Stop(
                    stop_id=i,
                    label=str(row["order_id"]),
                    latitude=lat,
                    longitude=lon,
                    weight_kg=wt,
                    service_min=3.0,
                    tw_start_min=0,
                    tw_end_min=tw_end,
                    is_express=is_exp,
                    cod_risk_score=risk,
                    cod_confirmed=True if is_pdp else (risk < 0.14),
                )
            )
    else:
        for i in range(1, n_customers + 1):
            lat = round(float(hub["latitude"]) + float(rng.normal(0.0, 0.022)), 6)
            lon = round(float(hub["longitude"]) + float(rng.normal(0.0, 0.022)), 6)
            is_exp = i <= max(3, n_customers // 5)
            tw_end = 90 if is_exp else (150 + (i % 4) * 35)
            dist_est = haversine_km(depot.latitude, depot.longitude, lat, lon) * 1.4
            risk = _observable_cod_risk(float(rng.uniform(800, 7500)), dist_est, 19)
            is_pdp = i > n_customers - 2 * include_pdp_pairs
            wt = round(float(rng.uniform(0.6, 1.75)), 2) if n_riders == 1 else round(float(rng.uniform(0.7, 2.0)), 2)
            stops.append(
                Stop(
                    stop_id=i,
                    label=f"ORD-{i:03d}",
                    latitude=lat,
                    longitude=lon,
                    weight_kg=wt,
                    service_min=3.0,
                    tw_start_min=0,
                    tw_end_min=tw_end,
                    is_express=is_exp,
                    cod_risk_score=risk,
                    cod_confirmed=True if is_pdp else (risk < 0.14),
                )
            )

    pdp_pairs: list[tuple[int, int]] = []
    for p_idx in range(include_pdp_pairs):
        p_node = n_customers - 2 * p_idx - 1
        d_node = n_customers - 2 * p_idx
        if p_node > 1 and d_node > p_node:
            pdp_pairs.append((p_node, d_node))

    dist_mat, time_mat, source = _compute_road_matrices(stops, use_road_network=use_road_network)

    if use_day1_data and day1_riders_path.exists():
        df_r = pd.read_parquet(day1_riders_path)
        r_ids = df_r[df_r["hub_id"] == hub_id]["rider_id"].head(n_riders).tolist()
        while len(r_ids) < n_riders:
            r_ids.append(f"RDR-{len(r_ids) + 1:04d}")
    else:
        r_ids = [f"RDR-{k + 1:04d}" for k in range(n_riders)]

    vehicles = [VehicleSpec(vehicle_id=rid, capacity_kg=25.0) for rid in r_ids]
    return VRPInstance(
        name=f"Lahore-{hub['area_name']}-{n_customers}stops-{n_riders}riders",
        stops=stops,
        vehicles=vehicles,
        distance_m_matrix=dist_mat,
        time_min_matrix=time_mat,
        pickup_delivery_pairs=pdp_pairs,
        matrix_source=source,
    )
