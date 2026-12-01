"""Road network utilities: loading, coordinate validation, and metric distance helpers."""

from __future__ import annotations

import math
from pathlib import Path

import networkx as nx
import osmnx as ox

from app.core.config import get_settings
from app.core.exceptions import GeospatialError

EARTH_RADIUS_KM = 6371.0088

# Generous Lahore metropolitan bounds for coordinate validation
LAHORE_LAT_MIN, LAHORE_LAT_MAX = 31.15, 31.80
LAHORE_LON_MIN, LAHORE_LON_MAX = 74.00, 74.65


def validate_coordinates(lat: float, lon: float, enforce_lahore: bool = False) -> None:
    """Validate geographic latitude/longitude and optionally Lahore bounds."""
    if not (-90.0 <= lat <= 90.0) or not (-180.0 <= lon <= 180.0):
        raise GeospatialError(f"Invalid geographic coordinates: ({lat}, {lon})")
    if math.isnan(lat) or math.isnan(lon):
        raise GeospatialError("Coordinates contain NaN.")
    if enforce_lahore and not (
        LAHORE_LAT_MIN <= lat <= LAHORE_LAT_MAX and LAHORE_LON_MIN <= lon <= LAHORE_LON_MAX
    ):
        raise GeospatialError(
            f"Coordinates ({lat}, {lon}) are outside Lahore operational bounds."
        )


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle Haversine distance in kilometres."""
    validate_coordinates(lat1, lon1)
    validate_coordinates(lat2, lon2)
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    return 2.0 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle Haversine distance in metres."""
    return haversine_km(lat1, lon1, lat2, lon2) * 1000.0


def load_road_network(graphml_path: Path | None = None) -> nx.MultiDiGraph:
    """Load the processed Lahore road network from GraphML."""
    settings = get_settings()
    path = graphml_path or (settings.processed_dir / "lahore_drive.graphml")
    if not path.exists():
        raise GeospatialError(
            f"Road network file not found at {path}. Run scripts/build_network.py first."
        )
    graph = ox.load_graphml(path)
    # Ensure numeric edge weights after GraphML reload
    for _, _, _, data in graph.edges(keys=True, data=True):
        if "length" in data:
            data["length"] = float(data["length"])
        if "travel_time" in data:
            data["travel_time"] = float(data["travel_time"])
        if "speed_kph" in data:
            data["speed_kph"] = float(data["speed_kph"])
    return graph


def nearest_network_node(graph: nx.MultiDiGraph, lat: float, lon: float) -> int:
    """Find the nearest road network node to (lat, lon)."""
    validate_coordinates(lat, lon)
    if "crs" not in graph.graph:
        graph.graph["crs"] = "EPSG:4326"
    return int(ox.distance.nearest_nodes(graph, X=lon, Y=lat))
