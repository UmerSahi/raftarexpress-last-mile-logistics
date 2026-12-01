"""RaftarExpress FastAPI application entrypoint."""

from fastapi import Depends, FastAPI

from app.api.dependencies import get_routing_engine
from app.api.routes import addresses, analytics, routing
from app.api.schemas import HealthResponse
from app.core.config import get_settings
from app.database.session import check_database_health
from app.geospatial.routing_engine import RoutingEngine

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="AI Last-Mile Logistics & Geospatial Intelligence API for Lahore, Pakistan.",
)

app.include_router(routing.router)
app.include_router(addresses.router)
app.include_router(analytics.router)


@app.get("/health", response_model=HealthResponse, tags=["Health"])
def health_check(routing_engine: RoutingEngine = Depends(get_routing_engine)) -> HealthResponse:
    """Report service, database, and routing backend health."""
    db_status = check_database_health()
    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        environment=settings.app_env,
        database_connected=bool(db_status.get("connected", False)),
        routing_backend=routing_engine.backend.name,
    )
