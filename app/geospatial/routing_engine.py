"""Modular routing engine supporting OSRM, local NetworkX fallback, and future Valhalla.

IMPORTANT ENGINEERING NOTE:
OSRM's default `car` profile is NOT a true motorcycle routing profile. In Lahore,
motorcycle riders filter through traffic and navigate narrow streets differently
from cars. Travel durations from OSRM `car` or NetworkX road-class speeds are
baseline road estimates, not exact rider travel times. The `RoutingBackend`
abstraction is designed so a motorcycle-tuned Valhalla or custom OSRM profile
can be plugged in without changing callers.
"""

from __future__ import annotations

import hashlib
import json
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import networkx as nx
import numpy as np

from app.core.config import get_settings
from app.core.exceptions import RoutingError, UnreachableRouteError
from app.core.logging import get_logger
from app.geospatial.road_network import (
    load_road_network,
    validate_coordinates,
)

logger = get_logger(__name__)


@dataclass(frozen=True)
class RouteResult:
    """Standardized route calculation response."""

    origin: tuple[float, float]
    destination: tuple[float, float]
    distance_m: float
    distance_km: float
    duration_s: float
    duration_min: float
    geometry: list[tuple[float, float]]  # [(lat, lon), ...]
    backend: str
    cached: bool = False


@dataclass(frozen=True)
class MatrixResult:
    """Standardized N x M travel-time and distance matrix response."""

    origins: list[tuple[float, float]]
    destinations: list[tuple[float, float]]
    durations_s: list[list[float | None]]
    distances_m: list[list[float | None]]
    backend: str
    cached: bool = False


class RoutingBackend(ABC):
    """Abstract interface for routing backends (OSRM, NetworkX, Valhalla)."""

    name: str = "abstract"

    @abstractmethod
    def route(self, origin: tuple[float, float], destination: tuple[float, float]) -> RouteResult:
        """Compute point-to-point route."""

    @abstractmethod
    def matrix(
        self,
        origins: list[tuple[float, float]],
        destinations: list[tuple[float, float]],
    ) -> MatrixResult:
        """Compute many-to-many travel-time and distance matrix."""

    def healthcheck(self) -> bool:
        """Return True if backend is ready to serve requests."""
        return True


class OSRMBackend(RoutingBackend):
    """OSRM HTTP client using Route API and Table API with retries and timeouts."""

    name = "osrm"

    def __init__(
        self,
        base_url: str | None = None,
        timeout_seconds: float | None = None,
        max_retries: int | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        settings = get_settings()
        self.base_url = (base_url or settings.osrm_base_url).rstrip("/")
        self.timeout_seconds = timeout_seconds or settings.osrm_timeout_seconds
        self.max_retries = max_retries or settings.osrm_max_retries
        self._client = client or httpx.Client(timeout=self.timeout_seconds)

    def _get_with_retry(self, url: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        last_exc: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                resp = self._client.get(url, params=params)
                resp.raise_for_status()
                return resp.json()
            except Exception as exc:
                last_exc = exc
                logger.warning("OSRM request failed (attempt %d/%d): %s", attempt, self.max_retries, exc)
                if attempt < self.max_retries:
                    time.sleep(0.3 * attempt)
        raise RoutingError(f"OSRM request failed after {self.max_retries} attempts: {last_exc}")

    def healthcheck(self) -> bool:
        try:
            resp = self._client.get(f"{self.base_url}/route/v1/driving/74.3587,31.5204;74.3436,31.5102")
            return resp.status_code == 200
        except Exception:
            return False

    def route(self, origin: tuple[float, float], destination: tuple[float, float]) -> RouteResult:
        validate_coordinates(*origin)
        validate_coordinates(*destination)
        coords = f"{origin[1]},{origin[0]};{destination[1]},{destination[0]}"
        url = f"{self.base_url}/route/v1/driving/{coords}"
        data = self._get_with_retry(
            url, params={"overview": "full", "geometries": "geojson"}
        )
        if data.get("code") != "Ok" or not data.get("routes"):
            raise UnreachableRouteError(
                f"OSRM could not route {origin} -> {destination}: {data.get('code')}"
            )
        route = data["routes"][0]
        dist_m = float(route["distance"])
        dur_s = float(route["duration"])
        raw_coords = route.get("geometry", {}).get("coordinates", [])
        geometry = [(float(lat), float(lon)) for lon, lat in raw_coords]
        return RouteResult(
            origin=origin,
            destination=destination,
            distance_m=round(dist_m, 2),
            distance_km=round(dist_m / 1000.0, 3),
            duration_s=round(dur_s, 2),
            duration_min=round(dur_s / 60.0, 2),
            geometry=geometry,
            backend=self.name,
        )

    def matrix(
        self,
        origins: list[tuple[float, float]],
        destinations: list[tuple[float, float]],
    ) -> MatrixResult:
        if not origins or not destinations:
            raise RoutingError("Origins and destinations must be non-empty.")
        for pt in origins + destinations:
            validate_coordinates(*pt)

        all_pts = origins + destinations
        coords_str = ";".join(f"{lon},{lat}" for lat, lon in all_pts)
        src_idx = ";".join(str(i) for i in range(len(origins)))
        dst_idx = ";".join(str(len(origins) + j) for j in range(len(destinations)))
        url = f"{self.base_url}/table/v1/driving/{coords_str}"
        data = self._get_with_retry(
            url,
            params={
                "sources": src_idx,
                "destinations": dst_idx,
                "annotations": "duration,distance",
            },
        )
        if data.get("code") != "Ok":
            raise RoutingError(f"OSRM table error: {data.get('code')}")
        return MatrixResult(
            origins=origins,
            destinations=destinations,
            durations_s=data.get("durations", []),
            distances_m=data.get("distances", []),
            backend=self.name,
        )


class NetworkXRoutingBackend(RoutingBackend):
    """Local road-network routing backend using the extracted Lahore OSM graph."""

    name = "networkx"

    def __init__(self, graph: nx.MultiDiGraph | None = None) -> None:
        self._graph = graph
        self._kdtree: Any = None
        self._node_ids: list[int] = []

    @property
    def graph(self) -> nx.MultiDiGraph:
        if self._graph is None:
            self._graph = load_road_network()
        return self._graph

    def _nearest_node(self, lat: float, lon: float) -> int:
        """O(log N) cached cKDTree nearest-node lookup."""
        if self._kdtree is None:
            from scipy.spatial import cKDTree

            coords = []
            node_ids = []
            for nid, data in self.graph.nodes(data=True):
                node_ids.append(nid)
                coords.append((float(data["y"]), float(data["x"])))
            self._node_ids = node_ids
            self._kdtree = cKDTree(np.asarray(coords, dtype=np.float64))
        _, idx = self._kdtree.query([lat, lon])
        return int(self._node_ids[int(idx)])

    def route(self, origin: tuple[float, float], destination: tuple[float, float]) -> RouteResult:
        validate_coordinates(*origin)
        validate_coordinates(*destination)
        orig_node = self._nearest_node(origin[0], origin[1])
        dest_node = self._nearest_node(destination[0], destination[1])

        try:
            path = nx.shortest_path(self.graph, orig_node, dest_node, weight="travel_time")
        except nx.NetworkXNoPath as exc:
            raise UnreachableRouteError(f"No road path between {origin} and {destination}") from exc

        total_dist_m = 0.0
        total_dur_s = 0.0
        geometry: list[tuple[float, float]] = []
        for idx, node_id in enumerate(path):
            node_data = self.graph.nodes[node_id]
            geometry.append((float(node_data["y"]), float(node_data["x"])))
            if idx + 1 < len(path):
                edge_dict = self.graph.get_edge_data(node_id, path[idx + 1])
                best_edge = min(edge_dict.values(), key=lambda d: float(d.get("travel_time", 1e9)))
                total_dist_m += float(best_edge.get("length", 0.0))
                total_dur_s += float(best_edge.get("travel_time", 0.0))

        return RouteResult(
            origin=origin,
            destination=destination,
            distance_m=round(total_dist_m, 2),
            distance_km=round(total_dist_m / 1000.0, 3),
            duration_s=round(total_dur_s, 2),
            duration_min=round(total_dur_s / 60.0, 2),
            geometry=geometry,
            backend=self.name,
        )

    def matrix(
        self,
        origins: list[tuple[float, float]],
        destinations: list[tuple[float, float]],
    ) -> MatrixResult:
        if not origins or not destinations:
            raise RoutingError("Origins and destinations must be non-empty.")
        durations: list[list[float | None]] = []
        distances: list[list[float | None]] = []
        for orig in origins:
            row_dur: list[float | None] = []
            row_dist: list[float | None] = []
            for dest in destinations:
                try:
                    res = self.route(orig, dest)
                    row_dur.append(res.duration_s)
                    row_dist.append(res.distance_m)
                except UnreachableRouteError:
                    row_dur.append(None)
                    row_dist.append(None)
            durations.append(row_dur)
            distances.append(row_dist)
        return MatrixResult(
            origins=origins,
            destinations=destinations,
            durations_s=durations,
            distances_m=distances,
            backend=self.name,
        )


class ValhallaBackend(RoutingBackend):
    """Placeholder interface for future motorcycle-profile Valhalla routing."""

    name = "valhalla"

    def __init__(self, base_url: str = "http://localhost:8002") -> None:
        self.base_url = base_url

    def healthcheck(self) -> bool:
        return False

    def route(self, origin: tuple[float, float], destination: tuple[float, float]) -> RouteResult:
        raise NotImplementedError("Valhalla motorcycle backend is reserved for future integration.")

    def matrix(
        self,
        origins: list[tuple[float, float]],
        destinations: list[tuple[float, float]],
    ) -> MatrixResult:
        raise NotImplementedError("Valhalla motorcycle backend is reserved for future integration.")


class RoutingEngine:
    """High-level routing facade with disk caching and automatic backend selection."""

    def __init__(
        self,
        backend: RoutingBackend | None = None,
        cache_dir: Path | None = None,
    ) -> None:
        settings = get_settings()
        self.cache_dir = cache_dir or (settings.cache_dir / "routing")
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        if backend is not None:
            self.backend = backend
        elif settings.routing_backend == "osrm":
            self.backend = OSRMBackend()
        elif settings.routing_backend == "networkx":
            self.backend = NetworkXRoutingBackend()
        else:
            osrm = OSRMBackend()
            if osrm.healthcheck():
                self.backend = osrm
                logger.info("RoutingEngine selected OSRMBackend.")
            else:
                self.backend = NetworkXRoutingBackend()
                logger.info("OSRM unavailable; RoutingEngine fell back to NetworkXRoutingBackend.")

    def _cache_key(self, prefix: str, payload: Any) -> Path:
        digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:24]
        return self.cache_dir / f"{prefix}_{self.backend.name}_{digest}.json"

    def route(self, origin: tuple[float, float], destination: tuple[float, float]) -> RouteResult:
        key_file = self._cache_key("route", [origin, destination])
        if key_file.exists():
            data = json.loads(key_file.read_text(encoding="utf-8"))
            data["cached"] = True
            data["origin"] = tuple(data["origin"])
            data["destination"] = tuple(data["destination"])
            data["geometry"] = [tuple(pt) for pt in data["geometry"]]
            return RouteResult(**data)

        result = self.backend.route(origin, destination)
        key_file.write_text(
            json.dumps(
                {
                    "origin": result.origin,
                    "destination": result.destination,
                    "distance_m": result.distance_m,
                    "distance_km": result.distance_km,
                    "duration_s": result.duration_s,
                    "duration_min": result.duration_min,
                    "geometry": result.geometry,
                    "backend": result.backend,
                }
            ),
            encoding="utf-8",
        )
        return result

    def matrix(
        self,
        origins: list[tuple[float, float]],
        destinations: list[tuple[float, float]],
    ) -> MatrixResult:
        key_file = self._cache_key("matrix", [origins, destinations])
        if key_file.exists():
            data = json.loads(key_file.read_text(encoding="utf-8"))
            data["cached"] = True
            data["origins"] = [tuple(pt) for pt in data["origins"]]
            data["destinations"] = [tuple(pt) for pt in data["destinations"]]
            return MatrixResult(**data)

        result = self.backend.matrix(origins, destinations)
        key_file.write_text(
            json.dumps(
                {
                    "origins": result.origins,
                    "destinations": result.destinations,
                    "durations_s": result.durations_s,
                    "distances_m": result.distances_m,
                    "backend": result.backend,
                }
            ),
            encoding="utf-8",
        )
        return result


def compute_straight_vs_road_comparison(
    engine: RoutingEngine,
    od_pairs: list[tuple[tuple[float, float], tuple[float, float]]],
) -> dict[str, Any]:
    """Compare Haversine straight-line distance vs actual road distance for OD pairs."""
    from app.geospatial.road_network import haversine_km

    rows: list[dict[str, Any]] = []
    unavailable_count = 0
    for idx, (orig, dest) in enumerate(od_pairs):
        try:
            straight_km = haversine_km(orig[0], orig[1], dest[0], dest[1])
            if straight_km < 0.05:
                continue
            route = engine.route(orig, dest)
            ratio = route.distance_km / straight_km if straight_km > 0 else np.nan
            rows.append(
                {
                    "pair_id": idx,
                    "orig_lat": orig[0],
                    "orig_lon": orig[1],
                    "dest_lat": dest[0],
                    "dest_lon": dest[1],
                    "straight_km": round(straight_km, 3),
                    "road_km": route.distance_km,
                    "detour_ratio": round(ratio, 3),
                    "duration_min": route.duration_min,
                    "backend": route.backend,
                }
            )
        except Exception:
            unavailable_count += 1

    return {"rows": rows, "unavailable_count": unavailable_count}
