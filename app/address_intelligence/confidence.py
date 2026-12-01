"""Explainable address confidence scoring and end-to-end address resolution pipeline."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from app.address_intelligence.geocoder import (
    GeocodingProvider,
    NominatimProvider,
    geocode_with_fallback,
)
from app.address_intelligence.landmark_matcher import LandmarkMatcher
from app.address_intelligence.normalizer import normalize_address
from app.address_intelligence.parser import (
    AddressParserProvider,
    ParsedAddress,
    get_address_parser,
)
from app.geospatial.road_network import (
    LAHORE_LAT_MAX,
    LAHORE_LAT_MIN,
    LAHORE_LON_MAX,
    LAHORE_LON_MIN,
)


class AddressResolutionResult(BaseModel):
    """Complete output of the Address Intelligence Pipeline."""

    original_address: str
    normalized_address: str
    parsed_components: ParsedAddress
    latitude: float | None
    longitude: float | None
    matched_landmark: str | None
    geocoding_provider: str
    confidence_score: float
    confidence_category: Literal["High", "Medium", "Low", "Unresolved"]
    resolution_method: str
    failure_reason: str | None = None


def compute_confidence_score(
    parsed: ParsedAddress,
    match_quality: float,
    landmark_score: float,
    latitude: float | None,
    longitude: float | None,
    resolution_method: str,
) -> tuple[float, Literal["High", "Medium", "Low", "Unresolved"]]:
    """Compute an explainable heuristic confidence score in [0.0, 1.0].

    Explicit Formula (uncalibrated heuristic, NOT a statistical probability):
        score = 0.35 * geocoding_match_quality
              + 0.25 * address_completeness
              + 0.20 * landmark_match_quality
              + 0.10 * geographic_plausibility
              + 0.10 * resolution_specificity_bonus
    """
    if latitude is None or longitude is None:
        return 0.0, "Unresolved"

    # Completeness over 6 key Pakistani address slots
    filled = sum(
        1
        for val in (
            parsed.house_number,
            parsed.street_number or parsed.street_name,
            parsed.block or parsed.sector or parsed.phase,
            parsed.society or parsed.area,
            parsed.landmark,
            parsed.city,
        )
        if val
    )
    completeness = filled / 6.0

    in_lahore = (
        LAHORE_LAT_MIN <= latitude <= LAHORE_LAT_MAX
        and LAHORE_LON_MIN <= longitude <= LAHORE_LON_MAX
    )
    plausibility = 1.0 if in_lahore else 0.0

    specificity_bonus = {
        "nominatim_structured": 1.0,
        "landmark_exact": 0.8,
        "landmark_fuzzy": 0.6,
        "society_centroid": 0.25,
    }.get(resolution_method, 0.3)

    score = (
        0.35 * min(max(match_quality, 0.0), 1.0)
        + 0.25 * completeness
        + 0.20 * min(max(landmark_score, 0.0), 1.0)
        + 0.10 * plausibility
        + 0.10 * specificity_bonus
    )
    score = round(min(max(score, 0.0), 1.0), 3)

    if score >= 0.72:
        category: Literal["High", "Medium", "Low", "Unresolved"] = "High"
    elif score >= 0.45:
        category = "Medium"
    else:
        category = "Low"
    return score, category


class AddressIntelligencePipeline:
    """Facade combining normalization, parsing, landmark matching, geocoding, and scoring."""

    def __init__(
        self,
        parser: AddressParserProvider | None = None,
        geocoder: GeocodingProvider | None = None,
        landmark_matcher: LandmarkMatcher | None = None,
    ) -> None:
        self.parser = parser or get_address_parser()
        self.geocoder = geocoder or NominatimProvider()
        self.landmark_matcher = landmark_matcher or LandmarkMatcher()

    def resolve(self, raw_address: str) -> AddressResolutionResult:
        norm = normalize_address(raw_address)
        if norm.is_empty:
            return AddressResolutionResult(
                original_address=norm.original,
                normalized_address="",
                parsed_components=ParsedAddress(),
                latitude=None,
                longitude=None,
                matched_landmark=None,
                geocoding_provider="unresolved",
                confidence_score=0.0,
                confidence_category="Unresolved",
                resolution_method="none",
                failure_reason="Empty or whitespace-only address",
            )

        parsed = self.parser.parse(norm.normalized)
        lm_match = self.landmark_matcher.match(parsed.landmark) if parsed.landmark else None
        geo = geocode_with_fallback(parsed, self.geocoder, self.landmark_matcher)

        lm_score = (lm_match.similarity_score / 100.0) if lm_match else 0.0
        score, category = compute_confidence_score(
            parsed=parsed,
            match_quality=geo.match_quality,
            landmark_score=lm_score,
            latitude=geo.latitude,
            longitude=geo.longitude,
            resolution_method=geo.resolution_method,
        )

        return AddressResolutionResult(
            original_address=norm.original,
            normalized_address=norm.normalized,
            parsed_components=parsed,
            latitude=geo.latitude,
            longitude=geo.longitude,
            matched_landmark=lm_match.matched_name if lm_match else None,
            geocoding_provider=geo.provider,
            confidence_score=score,
            confidence_category=category,
            resolution_method=geo.resolution_method,
            failure_reason=geo.failure_reason,
        )
