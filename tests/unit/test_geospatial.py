"""Unit tests for geospatial modules: coordinates, Haversine, H3, and routing."""

from __future__ import annotations

from unittest.mock import MagicMock

import networkx as nx
import pandas as pd
import pytest
from app.core.exceptions import GeospatialError, UnreachableRouteError
from app.geospatial.h3_indexer import (
    aggregate_orders_by_h3,
    compare_h3_resolutions,
    h3_to_center,
    lat_lon_to_h3,
)
from app.geospatial.road_network import haversine_km, validate_coordinates
from app.geospatial.routing_engine import (
    NetworkXRoutingBackend,
    OSRMBackend,
    RoutingEngine,
)


def test_coordinate_validation() -> None:
    validate_coordinates(31.5204, 74.3587, enforce_lahore=True)
    with pytest.raises(GeospatialError):
        validate_coordinates(95.0, 74.35)
    with pytest.raises(GeospatialError):
        validate_coordinates(24.8607, 67.0011, enforce_lahore=True)  # Karachi


def test_haversine_distance() -> None:
    # Gulberg to DHA Phase 5 is roughly 7-9 km
    dist = haversine_km(31.5112, 74.3425, 31.4697, 74.4090)
    assert 6.5 < dist < 9.5


def test_h3_conversion_and_aggregation(tmp_path) -> None:
    cell = lat_lon_to_h3(31.5204, 74.3587, resolution=8)
    assert isinstance(cell, str) and len(cell) > 10
    clat, clon = h3_to_center(cell)
    assert 31.4 < clat < 31.6 and 74.2 < clon < 74.5

    just = compare_h3_resolutions(
        [(31.5204, 74.3587), (31.4697, 74.4090)],
        output_path=tmp_path / "h3_just.json",
    )
    assert just["selected_resolution"] == 8
    assert len(just["candidates"]) == 3

    orders = pd.DataFrame(
        {
            "order_id": ["O1", "O2"],
            "h3_index": [cell, cell],
            "delivery_status": ["delivered", "cod_refused"],
        }
    )
    agg = aggregate_orders_by_h3(orders)
    assert int(agg.iloc[0]["orders_count"]) == 2
    assert float(agg.iloc[0]["cod_refusal_rate"]) == 0.5


def test_networkx_routing_backend(tmp_path) -> None:
    g = nx.MultiDiGraph()
    g.add_node(1, x=74.34, y=31.51)
    g.add_node(2, x=74.35, y=31.52)
    g.add_node(3, x=74.36, y=31.53)
    g.add_edge(1, 2, length=1200.0, travel_time=120.0)
    g.add_edge(2, 3, length=1300.0, travel_time=130.0)

    backend = NetworkXRoutingBackend(graph=g)
    engine = RoutingEngine(backend=backend, cache_dir=tmp_path)
    res = engine.route((31.51, 74.34), (31.53, 74.36))
    assert res.distance_m == 2500.0
    assert res.duration_s == 250.0
    assert len(res.geometry) == 3

    mat = engine.matrix([(31.51, 74.34)], [(31.52, 74.35), (31.53, 74.36)])
    assert len(mat.durations_s) == 1
    assert len(mat.durations_s[0]) == 2


def test_osrm_backend_mocked() -> None:
    mock_client = MagicMock()
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "code": "Ok",
        "routes": [
            {
                "distance": 4200.0,
                "duration": 540.0,
                "geometry": {"coordinates": [[74.34, 31.51], [74.36, 31.52]]},
            }
        ],
    }
    mock_client.get.return_value = mock_resp

    backend = OSRMBackend(client=mock_client)
    res = backend.route((31.51, 74.34), (31.52, 74.36))
    assert res.distance_km == 4.2
    assert res.duration_min == 9.0
    assert res.backend == "osrm"

    mock_resp.json.return_value = {"code": "NoRoute", "routes": []}
    with pytest.raises(UnreachableRouteError):
        backend.route((31.51, 74.34), (31.52, 74.36))
