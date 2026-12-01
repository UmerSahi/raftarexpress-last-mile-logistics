"""Pydantic request and response schemas for the RaftarExpress FastAPI service."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    app_name: str
    environment: str
    database_connected: bool
    routing_backend: str


class MatrixRequest(BaseModel):
    origins: list[tuple[float, float]] = Field(..., min_length=1, max_length=25)
    destinations: list[tuple[float, float]] = Field(..., min_length=1, max_length=25)


class RouteResponse(BaseModel):
    origin: tuple[float, float]
    destination: tuple[float, float]
    distance_m: float
    distance_km: float
    duration_s: float
    duration_min: float
    geometry: list[tuple[float, float]]
    backend: str
    cached: bool


class MatrixResponse(BaseModel):
    origins: list[tuple[float, float]]
    destinations: list[tuple[float, float]]
    durations_s: list[list[float | None]]
    distances_m: list[list[float | None]]
    backend: str
    cached: bool


class AddressRequest(BaseModel):
    address: str = Field(..., min_length=1, max_length=500)


class NormalizeResponse(BaseModel):
    original: str
    normalized: str
    canonical_key: str
    has_urdu_script: bool
    is_empty: bool


class EvaluateAddressesRequest(BaseModel):
    addresses: list[str] = Field(..., min_length=1, max_length=100)


class AnalyticsSummaryResponse(BaseModel):
    status: str
    data: dict[str, Any]
