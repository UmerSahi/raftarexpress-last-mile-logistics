"""Unit tests for PostgreSQL/PostGIS SQLAlchemy schema and Alembic migrations."""

from __future__ import annotations

from app.database.models import Base


def test_all_expected_tables_registered() -> None:
    expected = {
        "hubs",
        "riders",
        "orders",
        "deliveries",
        "traffic_observations",
        "road_segments",
        "landmarks",
        "address_records",
        "address_evaluations",
        "h3_cells",
        "operational_events",
    }
    assert expected.issubset(set(Base.metadata.tables.keys()))


def test_spatial_columns_use_srid_4326() -> None:
    orders_tbl = Base.metadata.tables["orders"]
    dest_col = orders_tbl.c["destination"]
    assert dest_col.type.srid == 4326
    assert dest_col.type.geometry_type == "POINT"

    road_tbl = Base.metadata.tables["road_segments"]
    assert road_tbl.c["geometry"].type.srid == 4326
    assert road_tbl.c["geometry"].type.geometry_type == "LINESTRING"
