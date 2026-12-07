"""Redis-backed (with thread-safe in-memory fallback) live rider, order, geofence, and Kafka-topic state store."""

from __future__ import annotations

import json
import math
import threading
import time
from collections import deque
from dataclasses import asdict, dataclass
from functools import lru_cache
from typing import Any

from app.core.config import get_settings
from app.data_generation.demand_model import HUB_DEMAND_WEIGHTS, LAHORE_HUBS
from app.geospatial.road_network import haversine_km

KAFKA_TOPICS = (
    "gps.pings",
    "dispatch.events",
    "eta.updates",
    "geofence.alerts",
)


@dataclass
class RiderLiveState:
    rider_id: str
    name: str
    hub_id: str
    hub_name: str
    latitude: float
    longitude: float
    speed_kmh: float
    heading_deg: float
    status: str  # idle | en_route | arriving | break
    current_load_kg: float
    capacity_kg: float
    active_order_id: str | None
    stops_completed_today: int
    break_taken: bool
    updated_at_epoch: float
    last_geofence_event: str | None = None


@dataclass
class OrderLiveState:
    order_id: str
    customer_name: str
    hub_id: str
    area: str
    address: str
    dest_latitude: float
    dest_longitude: float
    status: str  # pending | assigned | out_for_delivery | arriving_geofence | delivered
    eta_p50_min: float
    eta_range: str
    assigned_rider_id: str | None
    assigned_rider_name: str | None
    weight_kg: float
    cod_amount_pkr: float
    cod_risk_tier: str
    cod_confirmed: bool
    dispatch_latency_ms: float
    updated_at_epoch: float


class RealtimeStateStore:
    """Real-time state manager: uses Redis when configured/reachable, or in-memory hash + ring buffer."""

    def __init__(self, redis_url: str = "", geofence_radius_m: float = 150.0, n_riders: int = 800) -> None:
        self._lock = threading.RLock()
        self.geofence_radius_m = geofence_radius_m
        self.backend_name = "in-memory"
        self._redis: Any = None
        if redis_url:
            try:
                import redis  # type: ignore[import-untyped]

                client = redis.Redis.from_url(redis_url, decode_responses=True, socket_connect_timeout=0.5)
                client.ping()
                self._redis = client
                self.backend_name = "redis"
            except Exception:
                self._redis = None
                self.backend_name = "in-memory"

        self._riders: dict[str, RiderLiveState] = {}
        self._orders: dict[str, OrderLiveState] = {}
        self._streams: dict[str, deque[dict[str, Any]]] = {t: deque(maxlen=400) for t in KAFKA_TOPICS}
        self._geofence_triggers: int = 0
        self._total_pings: int = 0
        self._total_dispatches: int = 0
        self._seed_initial_state(n_riders=n_riders)

    def _seed_initial_state(self, n_riders: int = 800) -> None:
        now = time.time()
        names = [
            "Kamran", "Bilal", "Usman", "Zain", "Hamza", "Saad", "Faisal", "Noman",
            "Imran", "Asif", "Salman", "Tariq", "Rizwan", "Waqas", "Kashif", "Adnan",
        ]
        # Allocate 800 riders proportionally to hub weights
        hub_indices: list[int] = []
        for idx, _hub in enumerate(LAHORE_HUBS):
            count = max(25, round(n_riders * HUB_DEMAND_WEIGHTS[idx]))
            hub_indices.extend([idx] * count)
        hub_indices = hub_indices[:n_riders]
        while len(hub_indices) < n_riders:
            hub_indices.append(len(hub_indices) % len(LAHORE_HUBS))

        for i in range(n_riders):
            h_idx = hub_indices[i]
            hub = LAHORE_HUBS[h_idx]
            angle = (i * 137.5) % 360.0
            radius = 0.004 + (i % 15) * 0.0018
            lat = round(float(hub["latitude"]) + radius * math.cos(math.radians(angle)), 6)
            lon = round(float(hub["longitude"]) + radius * math.sin(math.radians(angle)), 6)
            rid = f"RDR-{i + 1:04d}"
            r_name = f"{names[i % len(names)]} ({rid})"
            status = "en_route" if i % 3 == 0 else "idle"
            self._riders[rid] = RiderLiveState(
                rider_id=rid,
                name=r_name,
                hub_id=str(hub["hub_id"]),
                hub_name=str(hub["hub_name"]),
                latitude=lat,
                longitude=lon,
                speed_kmh=round(22.0 + (i % 9) * 1.5, 1) if status == "en_route" else 0.0,
                heading_deg=round(angle, 1),
                status=status,
                current_load_kg=round(2.5 + (i % 12) * 1.4, 2) if status == "en_route" else 0.0,
                capacity_kg=25.0,
                active_order_id=None,
                stops_completed_today=6 + (i % 14),
                break_taken=(i % 4 == 0),
                updated_at_epoch=now,
            )

        seed_orders = [
            ("ORD-1001", "Ali Raza", "HUB-LHR-01", "DHA Phase 6", "House 24, Street 8, DHA Phase 6, Lahore", 31.4697, 74.4390, "out_for_delivery", 28.0, "25–35 min", "RDR-0142", "Kamran (RDR-0142)", 2.4, 2850.0, "Medium", True),
            ("ORD-1002", "Sana Tariq", "HUB-LHR-03", "Johar Town", "H-Block, Johar Town, near Emporium Mall, Lahore", 31.4671, 74.2662, "assigned", 38.0, "35–45 min", "RDR-0088", "Bilal (RDR-0088)", 1.5, 0.0, "Low", True),
            ("ORD-1003", "Hamza Malik", "HUB-LHR-02", "Gulberg III", "Flat 12, Liberty Market, Gulberg III, Lahore", 31.5126, 74.3436, "out_for_delivery", 48.0, "45–55 min", "RDR-0311", "Usman (RDR-0311)", 3.1, 5400.0, "High", False),
            ("ORD-1004", "Ayesha Siddiqui", "HUB-LHR-04", "Model Town", "C-Block, Model Town Park Road, Lahore", 31.4805, 74.3239, "out_for_delivery", 14.0, "10–20 min", "RDR-0001", "Kamran (RDR-0001)", 1.8, 1650.0, "Low", True),
            ("ORD-1005", "Zeeshan Qureshi", "HUB-LHR-02", "Gulberg II", "Street 4, Main Boulevard, Gulberg II, Lahore", 31.5220, 74.3510, "assigned", 22.0, "15–25 min", "RDR-0002", "Bilal (RDR-0002)", 2.2, 4200.0, "High", False),
        ]
        for oid, cname, hid, area, addr, lat, lon, st, p50, erng, rid, rname, wt, cod, tier, conf in seed_orders:
            self._orders[oid] = OrderLiveState(
                order_id=oid,
                customer_name=cname,
                hub_id=hid,
                area=area,
                address=addr,
                dest_latitude=lat,
                dest_longitude=lon,
                status=st,
                eta_p50_min=p50,
                eta_range=erng,
                assigned_rider_id=rid,
                assigned_rider_name=rname,
                weight_kg=wt,
                cod_amount_pkr=cod,
                cod_risk_tier=tier,
                cod_confirmed=conf,
                dispatch_latency_ms=4.2,
                updated_at_epoch=now,
            )
            if rid in self._riders:
                self._riders[rid].active_order_id = oid
                self._riders[rid].status = "en_route"
                # Place RDR-0142 within 350m of ORD-1001 for live tracking demo
                self._riders[rid].latitude = round(lat - 0.0022, 6)
                self._riders[rid].longitude = round(lon - 0.0018, 6)

    def publish_event(self, topic: str, payload: dict[str, Any]) -> dict[str, Any]:
        event = {"topic": topic, "ts": round(time.time(), 3), **payload}
        with self._lock:
            if topic not in self._streams:
                self._streams[topic] = deque(maxlen=400)
            self._streams[topic].appendleft(event)
            if self._redis is not None:
                try:
                    self._redis.lpush(f"stream:{topic}", json.dumps(event))
                    self._redis.ltrim(f"stream:{topic}", 0, 399)
                except Exception:
                    pass
        return event

    def upsert_gps_ping(
        self,
        rider_id: str,
        latitude: float,
        longitude: float,
        speed_kmh: float = 24.0,
        heading_deg: float = 0.0,
        status: str | None = None,
        emit_event: bool = True,
    ) -> dict[str, Any]:
        now = time.time()
        geofence_hit: dict[str, Any] | None = None
        eta_push: dict[str, Any] | None = None

        with self._lock:
            rider = self._riders.get(rider_id)
            if rider is None:
                hub = LAHORE_HUBS[0]
                rider = RiderLiveState(
                    rider_id=rider_id,
                    name=f"Rider ({rider_id})",
                    hub_id=str(hub["hub_id"]),
                    hub_name=str(hub["hub_name"]),
                    latitude=latitude,
                    longitude=longitude,
                    speed_kmh=speed_kmh,
                    heading_deg=heading_deg,
                    status=status or "en_route",
                    current_load_kg=1.5,
                    capacity_kg=25.0,
                    active_order_id=None,
                    stops_completed_today=0,
                    break_taken=False,
                    updated_at_epoch=now,
                )
                self._riders[rider_id] = rider
            else:
                rider.latitude = round(latitude, 6)
                rider.longitude = round(longitude, 6)
                rider.speed_kmh = round(speed_kmh, 1)
                rider.heading_deg = round(heading_deg, 1)
                if status:
                    rider.status = status
                rider.updated_at_epoch = now

            self._total_pings += 1

            if self._redis is not None:
                try:
                    self._redis.hset("riders:live", rider_id, json.dumps(asdict(rider)))
                except Exception:
                    pass

            # Check geofence if rider has active order
            if rider.active_order_id and rider.active_order_id in self._orders:
                order = self._orders[rider.active_order_id]
                dist_m = haversine_km(latitude, longitude, order.dest_latitude, order.dest_longitude) * 1000.0
                rem_min = max(1.0, (dist_m / 1000.0) * 1.45 / max(speed_kmh, 14.0) * 60.0 + 2.0)
                lo = max(1, int(math.floor(rem_min / 5.0) * 5))
                hi = lo + 10
                order.eta_p50_min = round(rem_min, 1)
                order.eta_range = f"{lo}–{hi} min"
                order.updated_at_epoch = now

                if dist_m <= self.geofence_radius_m and order.status != "delivered":
                    order.status = "arriving_geofence"
                    rider.status = "arriving"
                    rider.last_geofence_event = f"ARRIVED {order.order_id} ({dist_m:.0f}m)"
                    self._geofence_triggers += 1
                    geofence_hit = {
                        "rider_id": rider_id,
                        "order_id": order.order_id,
                        "distance_m": round(dist_m, 1),
                        "radius_m": self.geofence_radius_m,
                        "event": "GEOFENCE_ARRIVAL",
                    }
                    if emit_event:
                        self.publish_event("geofence.alerts", geofence_hit)
                elif emit_event:
                    eta_push = {
                        "order_id": order.order_id,
                        "rider_id": rider_id,
                        "eta_p50_min": order.eta_p50_min,
                        "eta_range": order.eta_range,
                        "dist_m": round(dist_m, 1),
                    }
                    self.publish_event("eta.updates", eta_push)

        if emit_event:
            self.publish_event(
                "gps.pings",
                {
                    "rider_id": rider_id,
                    "hub_id": rider.hub_id,
                    "lat": rider.latitude,
                    "lon": rider.longitude,
                    "speed_kmh": rider.speed_kmh,
                },
            )
        return {
            "rider": asdict(rider),
            "geofence": geofence_hit,
            "eta_update": eta_push,
        }

    def get_rider_state(self, rider_id: str) -> dict[str, Any] | None:
        with self._lock:
            r = self._riders.get(rider_id)
            return asdict(r) if r else None

    def get_order_state(self, order_id: str) -> dict[str, Any] | None:
        with self._lock:
            o = self._orders.get(order_id.upper())
            if not o:
                return None
            rider = self._riders.get(o.assigned_rider_id) if o.assigned_rider_id else None
            return {
                **asdict(o),
                "rider_latitude": rider.latitude if rider else None,
                "rider_longitude": rider.longitude if rider else None,
                "rider_speed_kmh": rider.speed_kmh if rider else None,
            }

    def save_order(self, order: OrderLiveState) -> None:
        with self._lock:
            self._orders[order.order_id] = order
            self._total_dispatches += 1

    def mark_order_delivered(self, rider_id: str) -> dict[str, Any]:
        with self._lock:
            rider = self._riders.get(rider_id)
            if not rider:
                return {"updated": False, "reason": "Rider not found"}
            oid = rider.active_order_id
            if oid and oid in self._orders:
                order = self._orders[oid]
                order.status = "delivered"
                order.eta_p50_min = 0.0
                order.eta_range = "Delivered"
                order.updated_at_epoch = time.time()
            rider.status = "idle"
            rider.active_order_id = None
            rider.current_load_kg = 0.0
            rider.stops_completed_today += 1
            rider.updated_at_epoch = time.time()
        self.publish_event("dispatch.events", {"event": "DELIVERED", "rider_id": rider_id, "order_id": oid})
        return {"updated": True, "rider_id": rider_id, "order_id": oid}

    def get_fleet_snapshot(self, sample_riders: int = 80) -> dict[str, Any]:
        with self._lock:
            all_riders = list(self._riders.values())
            active = sum(1 for r in all_riders if r.status in {"en_route", "arriving"})
            idle = sum(1 for r in all_riders if r.status == "idle")
            step = max(1, len(all_riders) // sample_riders)
            # Ensure riders with active orders are always included
            prioritized = [r for r in all_riders if r.active_order_id]
            sampled = [r for r in all_riders[::step] if not r.active_order_id]
            visible = (prioritized + sampled)[:sample_riders]
            return {
                "store_backend": self.backend_name,
                "kafka_topics": list(KAFKA_TOPICS),
                "total_riders": len(all_riders),
                "active_riders": active,
                "idle_riders": idle,
                "total_pings_processed": self._total_pings,
                "total_dispatches_processed": self._total_dispatches,
                "geofence_triggers": self._geofence_triggers,
                "hubs": LAHORE_HUBS,
                "riders": [asdict(r) for r in visible],
                "orders": [asdict(o) for o in list(self._orders.values())[:25]],
                "recent_events": {t: list(self._streams[t])[:10] for t in KAFKA_TOPICS},
            }

    def list_riders(self, limit: int = 200) -> list[RiderLiveState]:
        with self._lock:
            return list(self._riders.values())[:limit]


@lru_cache(maxsize=1)
def get_state_store() -> RealtimeStateStore:
    settings = get_settings()
    return RealtimeStateStore(
        redis_url=settings.redis_url,
        geofence_radius_m=settings.geofence_radius_m,
        n_riders=800,
    )
