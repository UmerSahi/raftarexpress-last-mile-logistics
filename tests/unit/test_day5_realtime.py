"""Unit and WebSocket tests for Day 5 Real-Time Tracking, Dispatch, Geofencing & CEO Impact."""

from __future__ import annotations

import json

from app.api.main import app
from app.realtime.dispatcher import RealtimeDispatcher, run_realtime_load_test
from app.realtime.impact import compute_platform_impact
from app.realtime.state_store import RealtimeStateStore
from fastapi.testclient import TestClient

client = TestClient(app)


def test_realtime_dispatch_geofence_and_eta_push() -> None:
    store = RealtimeStateStore(redis_url="", geofence_radius_m=150.0, n_riders=24)
    dispatcher = RealtimeDispatcher(store)

    res = dispatcher.dispatch_order(
        order_id="ORD-7701",
        customer_name="Bilal Khan",
        area="Gulberg III",
        address="Street 9, Gulberg III, Lahore",
        dest_latitude=31.5126,
        dest_longitude=74.3436,
        weight_kg=2.0,
    )
    assert res["assigned_rider_id"].startswith("RDR-")
    assert res["dispatch_latency_ms"] < 100.0
    assert "min" in res["eta_range"]

    # Ping outside 150m -> ETA push, no geofence trigger
    far = store.upsert_gps_ping(res["assigned_rider_id"], latitude=31.5250, longitude=74.3550, speed_kmh=24.0)
    assert far["geofence"] is None
    assert far["eta_update"] is not None

    # Ping inside 150m -> triggers GEOFENCE_ARRIVAL
    near = store.upsert_gps_ping(res["assigned_rider_id"], latitude=31.5127, longitude=74.3437, speed_kmh=10.0)
    assert near["geofence"] is not None
    assert near["geofence"]["event"] == "GEOFENCE_ARRIVAL"


def test_realtime_800_rider_load_test_and_impact() -> None:
    lt = run_realtime_load_test(n_orders_day=25000, n_riders=800, ping_interval_s=10, ping_rounds=2, dispatch_burst=100)
    assert lt["achieved_ping_throughput_per_s"] >= lt["required_sustained_ping_rate_per_s"]
    assert lt["dispatch_latency_ms"]["p95"] < 50.0
    assert lt["geofences_triggered_in_test"] >= 20
    assert lt["sla_passed"] is True

    impact = compute_platform_impact(daily_orders=25000)
    sav = impact["savings_pkr"]
    assert sav["total_monthly_full_pkr"] > sav["total_monthly_conservative_50pct_pkr"] > 0
    assert impact["ab_test_design"]["recommended_duration_days"] >= 7


def test_realtime_api_websocket_and_prometheus_metrics() -> None:
    state_r = client.get("/realtime/state?sample_riders=12")
    assert state_r.status_code == 200
    assert state_r.json()["data"]["total_riders"] == 800

    disp_r = client.post(
        "/realtime/dispatch",
        json={"order_id": "ORD-8801", "customer_name": "Sara", "area": "DHA", "dest_latitude": 31.4697, "dest_longitude": 74.4090},
    )
    assert disp_r.status_code == 200
    assert disp_r.json()["data"]["order_id"] == "ORD-8801"

    track_r = client.get("/realtime/track/ORD-8801")
    assert track_r.status_code == 200
    assert track_r.json()["data"]["order_id"] == "ORD-8801"

    d5_r = client.get("/analytics/day5")
    assert d5_r.status_code == 200
    assert "savings_pkr" in d5_r.json()["data"]

    m_r = client.get("/metrics")
    assert m_r.status_code == 200
    assert "raftarexpress_gps_pings_total" in m_r.text

    with client.websocket_connect("/ws/tracking") as ws:
        snap = json.loads(ws.receive_text())
        assert snap["type"] == "snapshot"
        assert snap["snapshot"]["total_riders"] == 800
