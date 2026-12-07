"""RaftarExpress FastAPI application entrypoint."""

from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from app.api.dependencies import get_routing_engine
from app.api.routes import addresses, agents, analytics, ml, realtime, routing
from app.api.schemas import HealthResponse
from app.core.config import get_settings
from app.database.session import check_database_health
from app.geospatial.routing_engine import RoutingEngine
from app.realtime.state_store import get_state_store

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="AI Last-Mile Logistics & Geospatial Intelligence API for Lahore, Pakistan.",
)

app.include_router(routing.router)
app.include_router(addresses.router)
app.include_router(analytics.router)
app.include_router(agents.router)
app.include_router(ml.router)
app.include_router(realtime.router)

_FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"
if _FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(_FRONTEND_DIR)), name="static")

_MAP_SPECS: dict[str, tuple[str, str]] = {
    "h3_order_density.html": ("orders_count", "RaftarExpress Lahore Order Density (H3 Res 8)"),
    "h3_rider_distribution.html": ("available_riders", "RaftarExpress Rider Distribution (H3 Res 8)"),
    "h3_failure_density.html": ("failure_rate", "Delivery Failure Rate Density (H3 Res 8)"),
    "h3_cod_refusal_density.html": ("cod_refusal_rate", "COD Refusal Rate Density (H3 Res 8)"),
    "h3_delivery_duration.html": ("avg_delivery_min", "Average Delivery Duration (min) (H3 Res 8)"),
    "h3_supply_demand.html": ("supply_demand_ratio", "Rider Supply-to-Demand Ratio (H3 Res 8)"),
}


@app.get("/maps/{map_filename}", include_in_schema=False)
def serve_h3_map(map_filename: str) -> HTMLResponse:
    """Serve H3 heatmap HTML, generating on-demand from h3_cell_metrics.csv if absent."""
    if map_filename not in _MAP_SPECS:
        raise HTTPException(status_code=404, detail="Map layer not found.")
    map_path = settings.reports_dir / "maps" / map_filename
    if not map_path.exists():
        import pandas as pd

        from app.geospatial.h3_indexer import generate_h3_heatmap_html

        csv_path = settings.reports_dir / "metrics" / "h3_cell_metrics.csv"
        if not csv_path.exists():
            raise HTTPException(status_code=404, detail="H3 metrics CSV not found.")
        col, title = _MAP_SPECS[map_filename]
        generate_h3_heatmap_html(pd.read_csv(csv_path), col, title, map_path)
    return HTMLResponse(content=map_path.read_text(encoding="utf-8"))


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


@app.get("/metrics", response_class=PlainTextResponse, include_in_schema=False)
def prometheus_metrics() -> str:
    """Expose Prometheus-compatible operational metrics for monitoring."""
    store = get_state_store()
    snap = store.get_fleet_snapshot(sample_riders=10)
    lines = [
        "# HELP raftarexpress_riders_total Total tracked fleet riders.",
        "# TYPE raftarexpress_riders_total gauge",
        f"raftarexpress_riders_total {snap['total_riders']}",
        "# HELP raftarexpress_riders_active Currently active en-route or arriving riders.",
        "# TYPE raftarexpress_riders_active gauge",
        f"raftarexpress_riders_active {snap['active_riders']}",
        "# HELP raftarexpress_gps_pings_total Total GPS pings ingested.",
        "# TYPE raftarexpress_gps_pings_total counter",
        f"raftarexpress_gps_pings_total {snap['total_pings_processed']}",
        "# HELP raftarexpress_dispatches_total Total real-time order dispatches completed.",
        "# TYPE raftarexpress_dispatches_total counter",
        f"raftarexpress_dispatches_total {snap['total_dispatches_processed']}",
        "# HELP raftarexpress_geofence_triggers_total Total 150m arrival geofence triggers.",
        "# TYPE raftarexpress_geofence_triggers_total counter",
        f"raftarexpress_geofence_triggers_total {snap['geofence_triggers']}",
    ]
    return "\n".join(lines) + "\n"
