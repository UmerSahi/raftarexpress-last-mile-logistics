"""Integration tests for FastAPI endpoints using TestClient and dependency overrides."""

from __future__ import annotations

from unittest.mock import MagicMock

from app.api.dependencies import get_routing_engine
from app.api.main import app
from app.geospatial.routing_engine import MatrixResult, RouteResult
from fastapi.testclient import TestClient

client = TestClient(app)


def test_health_endpoint() -> None:
    mock_engine = MagicMock()
    mock_engine.backend.name = "mock_backend"
    app.dependency_overrides[get_routing_engine] = lambda: mock_engine
    resp = client.get("/health")
    app.dependency_overrides.clear()
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["routing_backend"] == "mock_backend"


def test_routing_endpoints_with_mocked_engine() -> None:
    mock_engine = MagicMock()
    mock_engine.route.return_value = RouteResult(
        origin=(31.51, 74.34),
        destination=(31.47, 74.40),
        distance_m=7500.0,
        distance_km=7.5,
        duration_s=900.0,
        duration_min=15.0,
        geometry=[(31.51, 74.34), (31.47, 74.40)],
        backend="mock",
    )
    mock_engine.matrix.return_value = MatrixResult(
        origins=[(31.51, 74.34)],
        destinations=[(31.47, 74.40)],
        durations_s=[[900.0]],
        distances_m=[[7500.0]],
        backend="mock",
    )
    app.dependency_overrides[get_routing_engine] = lambda: mock_engine

    r1 = client.get("/routing/route?orig_lat=31.51&orig_lon=74.34&dest_lat=31.47&dest_lon=74.40")
    assert r1.status_code == 200
    assert r1.json()["distance_km"] == 7.5

    r2 = client.post(
        "/routing/matrix",
        json={"origins": [[31.51, 74.34]], "destinations": [[31.47, 74.40]]},
    )
    assert r2.status_code == 200
    assert r2.json()["durations_s"] == [[900.0]]

    # Invalid coordinate validation
    r_bad = client.get("/routing/route?orig_lat=99&orig_lon=74.34&dest_lat=31.47&dest_lon=74.40")
    assert r_bad.status_code == 422

    app.dependency_overrides.clear()


def test_address_endpoints() -> None:
    r1 = client.post("/addresses/normalise", json={"address": "H.No 17, Blk C, M.T., Lhr"})
    assert r1.status_code == 200
    assert "House 17" in r1.json()["normalized"]

    r2 = client.post("/addresses/parse", json={"address": "House 24, Street 8, DHA Phase 6, Lahore"})
    assert r2.status_code == 200
    assert r2.json()["society"] == "DHA"
    assert r2.json()["phase"] == "6"

    r_empty = client.post("/addresses/normalise", json={"address": ""})
    assert r_empty.status_code == 422


def test_analytics_endpoints_return_generated_eda() -> None:
    for path in (
        "/analytics/orders",
        "/analytics/delivery-performance",
        "/analytics/hotspots",
        "/analytics/rider-utilisation",
        "/analytics/supply-demand",
    ):
        resp = client.get(path)
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"
