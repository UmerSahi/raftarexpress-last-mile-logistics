"""Rate-limited, cached Nominatim geocoding provider with landmark-assisted fallback."""

from __future__ import annotations

import hashlib
import json
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

import httpx

from app.address_intelligence.landmark_matcher import LandmarkMatcher
from app.address_intelligence.parser import ParsedAddress
from app.core.config import get_settings
from app.core.exceptions import GeospatialError
from app.core.logging import get_logger
from app.geospatial.road_network import validate_coordinates

logger = get_logger(__name__)

# Approximate centroids for major Lahore societies when Nominatim cannot resolve street-level
LAHORE_AREA_CENTROIDS: dict[str, tuple[float, float]] = {
    "dha": (31.4697, 74.4090),
    "johar town": (31.4697, 74.2728),
    "model town": (31.4835, 74.3274),
    "bahria town": (31.3688, 74.1806),
    "gulberg": (31.5112, 74.3425),
    "cavalry ground": (31.4986, 74.3712),
    "iqbal town": (31.5126, 74.2836),
    "allama iqbal town": (31.5126, 74.2836),
    "walled city": (31.5820, 74.3145),
    "township": (31.4545, 74.3025),
    "faisal town": (31.4748, 74.3037),
    "garden town": (31.5005, 74.3204),
    "shadman": (31.5390, 74.3310),
    "cantt": (31.5190, 74.3780),
    "sabzazar": (31.5150, 74.2540),
    "shahdara": (31.6175, 74.2940),
    "wapda town": (31.4342, 74.2650),
    "valencia": (31.4045, 74.2565),
}


@dataclass(frozen=True)
class GeocodeCandidate:
    """Raw geocoding result before final confidence scoring."""

    latitude: float | None
    longitude: float | None
    provider: str
    resolution_method: str
    match_quality: float  # [0, 1]
    failure_reason: str | None = None
    cached: bool = False


class GeocodingProvider(ABC):
    """Abstract geocoding provider interface."""

    @abstractmethod
    def geocode(self, query: str) -> GeocodeCandidate:
        """Resolve a query string into geographic coordinates."""


class NominatimProvider(GeocodingProvider):
    """Nominatim client respecting usage policy (User-Agent, rate limit, caching, retries)."""

    def __init__(
        self,
        base_url: str | None = None,
        user_agent: str | None = None,
        rate_limit_seconds: float | None = None,
        cache_dir: Path | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        settings = get_settings()
        self.base_url = (base_url or settings.nominatim_base_url).rstrip("/")
        self.user_agent = user_agent or settings.nominatim_user_agent
        self.rate_limit_seconds = (
            rate_limit_seconds if rate_limit_seconds is not None else settings.nominatim_rate_limit_seconds
        )
        self.cache_dir = cache_dir or (settings.cache_dir / "nominatim")
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._client = client or httpx.Client(
            timeout=10.0,
            headers={"User-Agent": self.user_agent},
        )
        self._last_request_ts = 0.0

    def _cache_file(self, query: str) -> Path:
        digest = hashlib.sha256(query.strip().lower().encode()).hexdigest()[:24]
        return self.cache_dir / f"{digest}.json"

    def geocode(self, query: str) -> GeocodeCandidate:
        if not query or not query.strip():
            return GeocodeCandidate(None, None, "nominatim", "none", 0.0, "Empty query")

        cfile = self._cache_file(query)
        if cfile.exists():
            data = json.loads(cfile.read_text(encoding="utf-8"))
            data["cached"] = True
            return GeocodeCandidate(**data)

        elapsed = time.monotonic() - self._last_request_ts
        if elapsed < self.rate_limit_seconds:
            time.sleep(self.rate_limit_seconds - elapsed)

        params: dict[str, str | int] = {
            "q": query,
            "format": "json",
            "limit": 1,
            "countrycodes": "pk",
        }

        last_err = None
        for attempt in range(1, 3):
            try:
                self._last_request_ts = time.monotonic()
                resp = self._client.get(f"{self.base_url}/search", params=params)
                resp.raise_for_status()
                results = resp.json()
                if not results:
                    res = GeocodeCandidate(None, None, "nominatim", "none", 0.0, "No Nominatim match")
                else:
                    lat = float(results[0]["lat"])
                    lon = float(results[0]["lon"])
                    validate_coordinates(lat, lon, enforce_lahore=True)
                    importance = float(results[0].get("importance", 0.5))
                    res = GeocodeCandidate(
                        latitude=lat,
                        longitude=lon,
                        provider="nominatim",
                        resolution_method="nominatim_structured",
                        match_quality=min(max(importance, 0.4), 1.0),
                    )
                cfile.write_text(json.dumps(res.__dict__), encoding="utf-8")
                return res
            except GeospatialError as exc:
                res = GeocodeCandidate(None, None, "nominatim", "none", 0.0, str(exc))
                cfile.write_text(json.dumps(res.__dict__), encoding="utf-8")
                return res
            except Exception as exc:
                last_err = str(exc)
                logger.warning("Nominatim attempt %d/2 failed: %s", attempt, exc)
                time.sleep(0.5 * attempt)

        return GeocodeCandidate(None, None, "nominatim", "none", 0.0, f"Service error: {last_err}")


def build_structured_query(parsed: ParsedAddress) -> str:
    """Construct a clean geocoding query from parsed Pakistani address components."""
    parts = [
        parsed.street_name,
        f"Block {parsed.block}" if parsed.block else None,
        f"Sector {parsed.sector}" if parsed.sector else None,
        f"Phase {parsed.phase}" if parsed.phase else None,
        parsed.society or parsed.area,
        parsed.landmark,
        parsed.city or "Lahore",
        "Pakistan",
    ]
    return ", ".join(p for p in parts if p)


def geocode_with_fallback(
    parsed: ParsedAddress,
    provider: GeocodingProvider,
    landmark_matcher: LandmarkMatcher,
    allow_area_fallback: bool = True,
) -> GeocodeCandidate:
    """Geocode using structured query, falling back to matched landmark or area centroid."""
    query = build_structured_query(parsed)
    primary = provider.geocode(query)
    if primary.latitude is not None and primary.longitude is not None:
        return primary

    # Fallback 1: Matched OSM landmark
    if parsed.landmark:
        anchor = (
            LAHORE_AREA_CENTROIDS.get(parsed.society.lower())
            if parsed.society
            else None
        )
        lm = landmark_matcher.match(parsed.landmark, anchor_coords=anchor)
        if lm.latitude is not None and lm.longitude is not None and lm.geographically_plausible:
            return GeocodeCandidate(
                latitude=lm.latitude,
                longitude=lm.longitude,
                provider="landmark_fallback",
                resolution_method=f"landmark_{lm.match_type}",
                match_quality=round(lm.similarity_score / 100.0 * 0.75, 3),
            )

    # Fallback 2: Known Lahore society/area centroid
    area_key = (parsed.society or parsed.area or "").lower()
    if allow_area_fallback and area_key in LAHORE_AREA_CENTROIDS:
        lat, lon = LAHORE_AREA_CENTROIDS[area_key]
        return GeocodeCandidate(
            latitude=lat,
            longitude=lon,
            provider="area_centroid_fallback",
            resolution_method="society_centroid",
            match_quality=0.42,
        )

    return GeocodeCandidate(
        latitude=None,
        longitude=None,
        provider="unresolved",
        resolution_method="unresolved",
        match_quality=0.0,
        failure_reason=primary.failure_reason or "Unable to resolve address",
    )
