"""Sub-second real-time dispatcher, fleet tick simulator, and 800-rider / 25k-orders load test."""

from __future__ import annotations

import math
import time
from typing import Any

import numpy as np

from app.data_generation.demand_model import LAHORE_HUBS
from app.geospatial.road_network import haversine_km
from app.realtime.state_store import OrderLiveState, RealtimeStateStore, RiderLiveState


class RealtimeDispatcher:
    """Sub-second dispatcher assigning orders to best available riders and pushing live ETAs."""

    def __init__(self, store: RealtimeStateStore) -> None:
        self.store = store

    def dispatch_order(
        self,
        order_id: str,
        customer_name: str,
        area: str,
        address: str,
        dest_latitude: float,
        dest_longitude: float,
        weight_kg: float = 1.8,
        cod_amount_pkr: float = 1500.0,
        cod_risk_tier: str = "Low",
        emit_event: bool = True,
    ) -> dict[str, Any]:
        t0 = time.perf_counter()

        # Find closest Lahore hub
        hub = min(
            LAHORE_HUBS,
            key=lambda h: haversine_km(float(h["latitude"]), float(h["longitude"]), dest_latitude, dest_longitude),
        )
        hub_id = str(hub["hub_id"])

        # Score candidate riders within capacity limit (25 kg)
        with self.store._lock:
            candidates: list[tuple[float, RiderLiveState]] = []
            for r in self.store._riders.values():
                if r.current_load_kg + weight_kg > r.capacity_kg:
                    continue
                d_km = haversine_km(r.latitude, r.longitude, dest_latitude, dest_longitude)
                busy_pen = 0.0 if r.status == "idle" else 2.2
                hub_bonus = -0.8 if r.hub_id == hub_id else 0.0
                score = d_km + busy_pen + hub_bonus
                candidates.append((score, r))
                if len(candidates) >= 24 and d_km < 2.5 and r.status == "idle":
                    break

            if not candidates:
                chosen = next(iter(self.store._riders.values()))
                dist_km = haversine_km(chosen.latitude, chosen.longitude, dest_latitude, dest_longitude)
            else:
                candidates.sort(key=lambda pair: pair[0])
                chosen = candidates[0][1]
                dist_km = haversine_km(chosen.latitude, chosen.longitude, dest_latitude, dest_longitude)

            road_km = max(0.5, dist_km * 1.45)
            prep_min = 9.5
            travel_min = (road_km / 24.0) * 60.0
            eta_p50 = round(prep_min + travel_min, 1)
            lo = max(5, int(math.floor((eta_p50 - 3.0) / 5.0) * 5))
            hi = lo + 10
            eta_range = f"{lo}–{hi} min"

            chosen.status = "en_route"
            chosen.active_order_id = order_id.upper()
            chosen.current_load_kg = round(chosen.current_load_kg + weight_kg, 2)
            chosen.speed_kmh = 25.0
            chosen.updated_at_epoch = time.time()

            latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            order = OrderLiveState(
                order_id=order_id.upper(),
                customer_name=customer_name,
                hub_id=hub_id,
                area=area,
                address=address,
                dest_latitude=round(dest_latitude, 6),
                dest_longitude=round(dest_longitude, 6),
                status="out_for_delivery",
                eta_p50_min=eta_p50,
                eta_range=eta_range,
                assigned_rider_id=chosen.rider_id,
                assigned_rider_name=chosen.name,
                weight_kg=weight_kg,
                cod_amount_pkr=cod_amount_pkr,
                cod_risk_tier=cod_risk_tier,
                cod_confirmed=(cod_risk_tier in {"Low", "Medium"}),
                dispatch_latency_ms=latency_ms,
                updated_at_epoch=time.time(),
            )
            self.store.save_order(order)

        if emit_event:
            self.store.publish_event(
                "dispatch.events",
                {
                    "event": "ORDER_DISPATCHED",
                    "order_id": order.order_id,
                    "rider_id": chosen.rider_id,
                    "hub_id": hub_id,
                    "road_km": round(road_km, 2),
                    "latency_ms": latency_ms,
                },
            )
            self.store.publish_event(
                "eta.updates",
                {
                    "order_id": order.order_id,
                    "rider_id": chosen.rider_id,
                    "eta_p50_min": eta_p50,
                    "eta_range": eta_range,
                },
            )

        return {
            "order_id": order.order_id,
            "hub_id": hub_id,
            "assigned_rider_id": chosen.rider_id,
            "assigned_rider_name": chosen.name,
            "road_km": round(road_km, 2),
            "eta_p50_min": eta_p50,
            "eta_range": eta_range,
            "dispatch_latency_ms": latency_ms,
            "geofence_radius_m": self.store.geofence_radius_m,
        }

    def simulate_fleet_tick(self, n_riders: int = 80, seed: int = 42) -> dict[str, Any]:
        """Advance sample riders smoothly toward targets/hubs and trigger geofence updates."""
        rng = np.random.default_rng(seed + int(time.time()) % 1000)
        geofence_hits: list[dict[str, Any]] = []
        updated_riders: list[dict[str, Any]] = []

        sample = self.store.list_riders(limit=n_riders)
        # Ensure riders with active orders always move toward destination
        with self.store._lock:
            active_first = [r for r in self.store._riders.values() if r.active_order_id]
        seen = set()
        batch = []
        for r in active_first + sample:
            if r.rider_id not in seen:
                seen.add(r.rider_id)
                batch.append(r)
            if len(batch) >= n_riders:
                break

        for r in batch:
            order = self.store.get_order_state(r.active_order_id) if r.active_order_id else None
            if order and order["status"] != "delivered":
                dlat = float(order["dest_latitude"]) - r.latitude
                dlon = float(order["dest_longitude"]) - r.longitude
                new_lat = r.latitude + 0.45 * dlat
                new_lon = r.longitude + 0.45 * dlon
                speed = 25.5
            else:
                rad = math.radians((r.heading_deg + float(rng.normal(0, 18))) % 360.0)
                new_lat = r.latitude + 0.0009 * math.cos(rad)
                new_lon = r.longitude + 0.0009 * math.sin(rad)
                speed = float(rng.uniform(18.0, 31.0)) if r.status == "en_route" else 0.0
            res = self.store.upsert_gps_ping(
                r.rider_id,
                latitude=new_lat,
                longitude=new_lon,
                speed_kmh=speed,
                heading_deg=r.heading_deg,
                emit_event=True,
            )
            updated_riders.append(res["rider"])
            if res["geofence"]:
                geofence_hits.append(res["geofence"])

        return {
            "ticks_processed": len(updated_riders),
            "geofence_hits": geofence_hits,
            "total_pings": self.store._total_pings,
            "total_geofence_triggers": self.store._geofence_triggers,
        }


def run_realtime_load_test(
    n_orders_day: int = 25000,
    n_riders: int = 800,
    ping_interval_s: int = 10,
    ping_rounds: int = 5,
    dispatch_burst: int = 800,
) -> dict[str, Any]:
    """Benchmark 800 riders pinging every 10s (80 pings/sec req) and peak 25k-orders/day dispatch."""
    store = RealtimeStateStore(redis_url="", geofence_radius_m=150.0, n_riders=n_riders)
    dispatcher = RealtimeDispatcher(store)
    rng = np.random.default_rng(42)

    required_ping_rate = n_riders / max(ping_interval_s, 1)  # 80.0 pings/sec
    required_order_rate_avg = n_orders_day / 86400.0  # ~0.29 orders/sec
    required_order_rate_peak = required_order_rate_avg * 3.0  # ~0.87 orders/sec dinner peak

    rider_ids = [f"RDR-{i + 1:04d}" for i in range(n_riders)]
    ping_latencies_ms: list[float] = []

    t_ping_start = time.perf_counter()
    for rnd in range(ping_rounds):
        for rid in rider_ids:
            r = store._riders[rid]
            tp0 = time.perf_counter()
            store.upsert_gps_ping(
                rid,
                latitude=r.latitude + float(rng.normal(0.0, 0.0004)),
                longitude=r.longitude + float(rng.normal(0.0, 0.0004)),
                speed_kmh=24.0,
                heading_deg=(r.heading_deg + 10.0) % 360.0,
                emit_event=(rnd == ping_rounds - 1),
            )
            ping_latencies_ms.append((time.perf_counter() - tp0) * 1000.0)
    ping_wall_s = max(time.perf_counter() - t_ping_start, 1e-6)
    total_pings = n_riders * ping_rounds

    # Order dispatch burst benchmark
    dispatch_latencies_ms: list[float] = []
    t_disp_start = time.perf_counter()
    for idx in range(dispatch_burst):
        hub = LAHORE_HUBS[idx % len(LAHORE_HUBS)]
        res = dispatcher.dispatch_order(
            order_id=f"LT-{idx + 1:05d}",
            customer_name=f"Customer {idx + 1}",
            area=str(hub["area_name"]),
            address=f"Street {idx % 30 + 1}, {hub['area_name']}, Lahore",
            dest_latitude=float(hub["latitude"]) + float(rng.normal(0.0, 0.015)),
            dest_longitude=float(hub["longitude"]) + float(rng.normal(0.0, 0.015)),
            weight_kg=1.6,
            cod_amount_pkr=1900.0,
            cod_risk_tier="Low",
            emit_event=False,
        )
        dispatch_latencies_ms.append(float(res["dispatch_latency_ms"]))
    disp_wall_s = max(time.perf_counter() - t_disp_start, 1e-6)

    # Trigger 25 explicit geofence arrival checks using 25 riders with active orders
    geofence_before = store._geofence_triggers
    active_pairs = [
        (r.rider_id, store._orders[r.active_order_id])
        for r in store._riders.values()
        if r.active_order_id and r.active_order_id in store._orders
    ][:25]
    for rid, o in active_pairs:
        store.upsert_gps_ping(
            rid,
            latitude=o.dest_latitude + 0.0003,  # ~43 m away (<150 m radius)
            longitude=o.dest_longitude + 0.0003,
            speed_kmh=12.0,
            emit_event=True,
        )
    geofences_verified = store._geofence_triggers - geofence_before

    p_arr = np.array(ping_latencies_ms)
    d_arr = np.array(dispatch_latencies_ms)
    achieved_ping_rate = round(total_pings / ping_wall_s, 1)
    achieved_disp_rate = round(dispatch_burst / disp_wall_s, 1)

    return {
        "target_daily_orders": n_orders_day,
        "target_riders": n_riders,
        "ping_interval_s": ping_interval_s,
        "required_sustained_ping_rate_per_s": round(required_ping_rate, 2),
        "required_avg_dispatch_rate_per_s": round(required_order_rate_avg, 2),
        "required_peak_dispatch_rate_per_s": round(required_order_rate_peak, 2),
        "total_gps_pings_executed": total_pings,
        "gps_ping_wall_time_s": round(ping_wall_s, 4),
        "achieved_ping_throughput_per_s": achieved_ping_rate,
        "ping_latency_ms": {
            "p50": round(float(np.percentile(p_arr, 50)), 4),
            "p95": round(float(np.percentile(p_arr, 95)), 4),
            "p99": round(float(np.percentile(p_arr, 99)), 4),
        },
        "total_dispatches_executed": dispatch_burst,
        "dispatch_wall_time_s": round(disp_wall_s, 4),
        "achieved_dispatch_throughput_per_s": achieved_disp_rate,
        "dispatch_latency_ms": {
            "p50": round(float(np.percentile(d_arr, 50)), 4),
            "p95": round(float(np.percentile(d_arr, 95)), 4),
            "p99": round(float(np.percentile(d_arr, 99)), 4),
        },
        "geofences_triggered_in_test": geofences_verified,
        "ping_headroom_factor": round(achieved_ping_rate / max(required_ping_rate, 1e-6), 1),
        "dispatch_headroom_factor": round(achieved_disp_rate / max(required_order_rate_peak, 1e-6), 1),
        "sla_passed": (
            achieved_ping_rate >= required_ping_rate
            and float(np.percentile(d_arr, 95)) < 50.0
            and geofences_verified >= 20
        ),
    }
