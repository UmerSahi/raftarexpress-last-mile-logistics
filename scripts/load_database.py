"""Load generated synthetic Parquet datasets into PostgreSQL + PostGIS using COPY."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from app.core.config import get_settings
from app.core.logging import get_logger
from app.database.repositories.logistics_repo import copy_dataframe_to_table
from app.database.session import check_database_health, engine
from app.geospatial.h3_indexer import h3_to_center, h3_to_wkt_polygon

logger = get_logger(__name__)


def _point_wkt(lat: float, lon: float) -> str:
    return f"SRID=4326;POINT({lon} {lat})"


def load_all(synthetic_dir: Path | None = None) -> None:
    settings = get_settings()
    sdir = synthetic_dir or settings.synthetic_dir

    health = check_database_health()
    if not health.get("connected"):
        raise RuntimeError(f"PostgreSQL is not reachable: {health.get('error')}")

    hubs = pd.read_parquet(sdir / "hubs.parquet")
    hubs["location"] = [_point_wkt(la, lo) for la, lo in zip(hubs["latitude"], hubs["longitude"], strict=False)]
    copy_dataframe_to_table(engine, hubs, "hubs")

    riders = pd.read_parquet(sdir / "riders.parquet")
    riders["location"] = [
        _point_wkt(la, lo) for la, lo in zip(riders["home_latitude"], riders["home_longitude"], strict=False)
    ]
    copy_dataframe_to_table(engine, riders, "riders")

    events = pd.read_parquet(sdir / "operational_events.parquet")
    copy_dataframe_to_table(engine, events, "operational_events")

    all_h3: set[str] = set()
    for batch_file in sorted((sdir / "orders_batches").glob("orders_day_*.parquet")):
        df_o = pd.read_parquet(batch_file)
        df_o["destination"] = [
            _point_wkt(la, lo) for la, lo in zip(df_o["dest_latitude"], df_o["dest_longitude"], strict=False)
        ]
        copy_dataframe_to_table(engine, df_o, "orders")
        all_h3.update(df_o["h3_index"].unique().tolist())

    for batch_file in sorted((sdir / "deliveries_batches").glob("deliveries_day_*.parquet")):
        df_d = pd.read_parquet(batch_file)
        copy_dataframe_to_table(engine, df_d, "deliveries")

    traffic = pd.read_parquet(sdir / "traffic_observations.parquet")
    copy_dataframe_to_table(engine, traffic, "traffic_observations")

    h3_rows = []
    for cell in sorted(all_h3):
        clat, clon = h3_to_center(cell)
        h3_rows.append(
            {
                "h3_index": cell,
                "resolution": settings.h3_resolution,
                "center_lat": clat,
                "center_lon": clon,
                "boundary": f"SRID=4326;{h3_to_wkt_polygon(cell)}",
                "zone_label": None,
            }
        )
    if h3_rows:
        copy_dataframe_to_table(engine, pd.DataFrame(h3_rows), "h3_cells")

    logger.info("Successfully loaded all RaftarExpress tables into PostgreSQL/PostGIS.")


if __name__ == "__main__":
    load_all()
