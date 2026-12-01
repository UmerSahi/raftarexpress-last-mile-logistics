"""RaftarExpress FastAPI application entrypoint."""

from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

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

_FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"
if _FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(_FRONTEND_DIR)), name="static")
if (settings.reports_dir / "maps").exists():
    app.mount("/maps", StaticFiles(directory=str(settings.reports_dir / "maps")), name="maps")


@app.get("/", include_in_schema=False)
def serve_console() -> FileResponse:
    """Serve the RaftarExpress Operations Console."""
    return FileResponse(_FRONTEND_DIR / "index.html")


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
