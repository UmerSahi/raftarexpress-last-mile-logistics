"""Real-Time Tracking, GPS Ping, Dispatch, Rider/Customer Views & WebSocket Stream."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from app.realtime.dispatcher import RealtimeDispatcher
from app.realtime.state_store import get_state_store

router = APIRouter(tags=["Real-Time Tracking & Dispatch"])

_ws_clients: set[WebSocket] = set()


async def _broadcast_ws(message: dict[str, Any]) -> None:
    if not _ws_clients:
        return
    dead: list[WebSocket] = []
    payload = json.dumps(message)
    for ws in list(_ws_clients):
        try:
            await ws.send_text(payload)
        except Exception:
            dead.append(ws)
    for ws in dead:
        _ws_clients.discard(ws)


class GPSPingRequest(BaseModel):
    rider_id: str = Field(..., examples=["RDR-0142"])
    latitude: float = Field(..., ge=31.0, le=32.0)
    longitude: float = Field(..., ge=74.0, le=75.0)
    speed_kmh: float = Field(default=24.0, ge=0.0, le=90.0)
    heading_deg: float = Field(default=90.0, ge=0.0, le=360.0)
    status: str | None = None


class DispatchOrderRequest(BaseModel):
    order_id: str = Field(..., examples=["ORD-5501"])
    customer_name: str = Field(default="Zara Ahmed")
    area: str = Field(default="Gulberg III")
    address: str = Field(default="Street 12, Gulberg III, Lahore")
    dest_latitude: float = Field(default=31.5126, ge=31.0, le=32.0)
    dest_longitude: float = Field(default=74.3436, ge=74.0, le=75.0)
    weight_kg: float = Field(default=1.8, gt=0.0, le=25.0)
    cod_amount_pkr: float = Field(default=2400.0, ge=0.0)
    cod_risk_tier: str = Field(default="Low")


@router.get("/realtime/state")
def get_realtime_state(sample_riders: int = 80) -> dict[str, Any]:
    """Return live Redis/in-memory fleet state, hubs, active orders, and Kafka topic tails."""
    store = get_state_store()
    return {"status": "ok", "data": store.get_fleet_snapshot(sample_riders=sample_riders)}


@router.post("/realtime/ping")
async def ingest_gps_ping(payload: GPSPingRequest) -> dict[str, Any]:
    """Ingest a rider GPS ping, update Redis/state store, check 150m geofence, and push WebSocket update."""
    store = get_state_store()
    result = store.upsert_gps_ping(
        rider_id=payload.rider_id,
        latitude=payload.latitude,
        longitude=payload.longitude,
        speed_kmh=payload.speed_kmh,
        heading_deg=payload.heading_deg,
        status=payload.status,
        emit_event=True,
    )
    await _broadcast_ws({"type": "gps_ping", **result})
    return {"status": "ok", "data": result}


@router.post("/realtime/dispatch")
async def dispatch_live_order(payload: DispatchOrderRequest) -> dict[str, Any]:
    """Sub-second real-time dispatch assigning optimal rider and pushing live ETA."""
    store = get_state_store()
    dispatcher = RealtimeDispatcher(store)
    result = dispatcher.dispatch_order(
        order_id=payload.order_id,
        customer_name=payload.customer_name,
        area=payload.area,
        address=payload.address,
        dest_latitude=payload.dest_latitude,
        dest_longitude=payload.dest_longitude,
        weight_kg=payload.weight_kg,
        cod_amount_pkr=payload.cod_amount_pkr,
        cod_risk_tier=payload.cod_risk_tier,
        emit_event=True,
    )
    await _broadcast_ws({"type": "dispatch", **result})
    return {"status": "ok", "data": result}


@router.post("/realtime/tick")
async def trigger_fleet_tick(n_riders: int = 80) -> dict[str, Any]:
    """Advance fleet positions by one 10-second tick, evaluate geofences, and broadcast."""
    store = get_state_store()
    dispatcher = RealtimeDispatcher(store)
    tick_res = dispatcher.simulate_fleet_tick(n_riders=n_riders)
    await _broadcast_ws({"type": "fleet_tick", "summary": tick_res, "snapshot": store.get_fleet_snapshot(sample_riders=60)})
    return {"status": "ok", "data": tick_res}


@router.get("/realtime/rider/{rider_id}")
def get_rider_dashboard(rider_id: str) -> dict[str, Any]:
    """Rider mobile view: live shift, load (kg), active order, and break status."""
    store = get_state_store()
    rider = store.get_rider_state(rider_id)
    if not rider:
        raise HTTPException(status_code=404, detail=f"Rider {rider_id} not found.")
    order = store.get_order_state(rider["active_order_id"]) if rider.get("active_order_id") else None
    return {"status": "ok", "data": {"rider": rider, "active_order": order}}


@router.post("/realtime/rider/{rider_id}/deliver")
async def complete_rider_delivery(rider_id: str) -> dict[str, Any]:
    """Mark a rider's active stop delivered and free capacity."""
    store = get_state_store()
    res = store.mark_order_delivered(rider_id)
    if not res.get("updated"):
        raise HTTPException(status_code=404, detail=res.get("reason", "Rider not found"))
    await _broadcast_ws({"type": "delivered", **res})
    return {"status": "ok", "data": res}


@router.get("/realtime/track/{order_id}")
def track_customer_order(order_id: str) -> dict[str, Any]:
    """Customer live tracking endpoint returning verified status, ETA range, and rider GPS."""
    store = get_state_store()
    order = store.get_order_state(order_id)
    if not order:
        raise HTTPException(status_code=404, detail=f"Order {order_id} not found.")
    return {"status": "ok", "data": order}


@router.websocket("/ws/tracking")
async def websocket_tracking_stream(websocket: WebSocket) -> None:
    """WebSocket stream pushing live rider GPS pings, dispatches, ETA updates & geofence alerts."""
    await websocket.accept()
    _ws_clients.add(websocket)
    store = get_state_store()
    try:
        await websocket.send_text(
            json.dumps({"type": "snapshot", "snapshot": store.get_fleet_snapshot(sample_riders=60)})
        )
        while True:
            try:
                raw = await asyncio.wait_for(websocket.receive_text(), timeout=20.0)
                if raw == "ping":
                    await websocket.send_text(
                        json.dumps({"type": "heartbeat", "pings": store._total_pings, "geofences": store._geofence_triggers})
                    )
            except TimeoutError:
                await websocket.send_text(
                    json.dumps({"type": "heartbeat", "pings": store._total_pings, "geofences": store._geofence_triggers})
                )
    except WebSocketDisconnect:
        pass
    finally:
        _ws_clients.discard(websocket)
