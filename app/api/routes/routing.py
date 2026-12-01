"""Routing API endpoints (/routing/route, /routing/matrix)."""

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.dependencies import get_routing_engine
from app.api.schemas import MatrixRequest, MatrixResponse, RouteResponse
from app.core.exceptions import GeospatialError, RoutingError, UnreachableRouteError
from app.geospatial.routing_engine import RoutingEngine

router = APIRouter(prefix="/routing", tags=["Routing"])


@router.get("/route", response_model=RouteResponse)
def calculate_route(
    orig_lat: float = Query(..., ge=-90, le=90),
    orig_lon: float = Query(..., ge=-180, le=180),
    dest_lat: float = Query(..., ge=-90, le=90),
    dest_lon: float = Query(..., ge=-180, le=180),
    engine: RoutingEngine = Depends(get_routing_engine),
) -> RouteResponse:
    """Calculate road route, distance, duration, and geometry between two coordinates."""
    try:
        res = engine.route((orig_lat, orig_lon), (dest_lat, dest_lon))
        return RouteResponse(**res.__dict__)
    except UnreachableRouteError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (GeospatialError, RoutingError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/matrix", response_model=MatrixResponse)
def calculate_matrix(
    payload: MatrixRequest,
    engine: RoutingEngine = Depends(get_routing_engine),
) -> MatrixResponse:
    """Calculate N x M travel-time and distance matrix."""
    try:
        res = engine.matrix(payload.origins, payload.destinations)
        return MatrixResponse(**res.__dict__)
    except (GeospatialError, RoutingError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
