"""Initial RaftarExpress PostGIS schema.

Revision ID: 0001_initial
Revises:
Create Date: 2026-11-30
"""

from alembic import op
import geoalchemy2
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis;")

    op.create_table(
        "hubs",
        sa.Column("hub_id", sa.String(32), primary_key=True),
        sa.Column("hub_name", sa.String(128), nullable=False),
        sa.Column("area_name", sa.String(128), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("location", geoalchemy2.Geometry("POINT", srid=4326), nullable=False),
        sa.Column("h3_index", sa.String(16), nullable=False),
        sa.Column("operational_capacity", sa.Integer(), nullable=False),
        sa.Column("open_hour", sa.SmallInteger(), nullable=False),
        sa.Column("close_hour", sa.SmallInteger(), nullable=False),
    )
    op.create_index("ix_hubs_h3_index", "hubs", ["h3_index"])

    op.create_table(
        "riders",
        sa.Column("rider_id", sa.String(32), primary_key=True),
        sa.Column("hub_id", sa.String(32), sa.ForeignKey("hubs.hub_id"), nullable=False),
        sa.Column("vehicle_type", sa.String(32), nullable=False),
        sa.Column("shift_name", sa.String(32), nullable=False),
        sa.Column("shift_start_hour", sa.SmallInteger(), nullable=False),
        sa.Column("shift_end_hour", sa.SmallInteger(), nullable=False),
        sa.Column("is_available", sa.Boolean(), nullable=False),
        sa.Column("historical_utilisation", sa.Float(), nullable=False),
        sa.Column("home_latitude", sa.Float(), nullable=False),
        sa.Column("home_longitude", sa.Float(), nullable=False),
        sa.Column("location", geoalchemy2.Geometry("POINT", srid=4326), nullable=False),
        sa.Column("h3_index", sa.String(16), nullable=False),
    )
    op.create_index("ix_riders_hub_id", "riders", ["hub_id"])
    op.create_index("ix_riders_h3_index", "riders", ["h3_index"])

    op.create_table(
        "orders",
        sa.Column("order_id", sa.String(40), primary_key=True),
        sa.Column("order_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("customer_address", sa.Text(), nullable=False),
        sa.Column("customer_segment", sa.String(32), nullable=False),
        sa.Column("dest_latitude", sa.Float(), nullable=False),
        sa.Column("dest_longitude", sa.Float(), nullable=False),
        sa.Column("destination", geoalchemy2.Geometry("POINT", srid=4326), nullable=False),
        sa.Column("hub_id", sa.String(32), sa.ForeignKey("hubs.hub_id"), nullable=False),
        sa.Column("rider_id", sa.String(32), sa.ForeignKey("riders.rider_id"), nullable=True),
        sa.Column("order_value_pkr", sa.Numeric(10, 2), nullable=False),
        sa.Column("payment_method", sa.String(16), nullable=False),
        sa.Column("cod_amount_pkr", sa.Numeric(10, 2), nullable=False),
        sa.Column("h3_index", sa.String(16), nullable=False),
        sa.Column("delivery_status", sa.String(32), nullable=False),
    )
    op.create_index("ix_orders_order_timestamp", "orders", ["order_timestamp"])
    op.create_index("ix_orders_h3_index", "orders", ["h3_index"])
    op.create_index("ix_orders_timestamp_status", "orders", ["order_timestamp", "delivery_status"])
    op.create_index("ix_orders_h3_timestamp", "orders", ["h3_index", "order_timestamp"])

    op.create_table(
        "deliveries",
        sa.Column("delivery_id", sa.String(40), primary_key=True),
        sa.Column("order_id", sa.String(40), sa.ForeignKey("orders.order_id"), unique=True, nullable=False),
        sa.Column("rider_id", sa.String(32), sa.ForeignKey("riders.rider_id"), nullable=False),
        sa.Column("dispatch_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("pickup_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("delivery_timestamp", sa.DateTime(timezone=True), nullable=True),
        sa.Column("estimated_duration_min", sa.Float(), nullable=False),
        sa.Column("actual_duration_min", sa.Float(), nullable=True),
        sa.Column("road_distance_km", sa.Float(), nullable=False),
        sa.Column("delivery_outcome", sa.String(32), nullable=False),
        sa.Column("failure_reason", sa.String(128), nullable=True),
        sa.Column("cod_refused", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_deliveries_outcome_cod", "deliveries", ["delivery_outcome", "cod_refused"])

    op.create_table(
        "traffic_observations",
        sa.Column("observation_id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("h3_index", sa.String(16), nullable=False),
        sa.Column("traffic_multiplier", sa.Float(), nullable=False),
        sa.Column("weather_condition", sa.String(32), nullable=False),
        sa.Column("congestion_category", sa.String(32), nullable=False),
    )
    op.create_index("ix_traffic_h3_time", "traffic_observations", ["h3_index", "observed_at"])

    op.create_table(
        "road_segments",
        sa.Column("segment_id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("osmid", sa.BigInteger(), nullable=True),
        sa.Column("u_node", sa.BigInteger(), nullable=False),
        sa.Column("v_node", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.String(256), nullable=True),
        sa.Column("highway_type", sa.String(64), nullable=False),
        sa.Column("length_m", sa.Float(), nullable=False),
        sa.Column("speed_kph", sa.Float(), nullable=False),
        sa.Column("travel_time_s", sa.Float(), nullable=False),
        sa.Column("geometry", geoalchemy2.Geometry("LINESTRING", srid=4326), nullable=False),
    )

    op.create_table(
        "landmarks",
        sa.Column("landmark_id", sa.String(40), primary_key=True),
        sa.Column("name", sa.String(256), nullable=False),
        sa.Column("normalized_name", sa.String(256), nullable=False),
        sa.Column("category", sa.String(64), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("location", geoalchemy2.Geometry("POINT", srid=4326), nullable=False),
        sa.Column("h3_index", sa.String(16), nullable=False),
    )

    op.create_table(
        "address_records",
        sa.Column("record_id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("original_address", sa.Text(), nullable=False),
        sa.Column("normalized_address", sa.Text(), nullable=False),
        sa.Column("parsed_components", postgresql.JSONB(), nullable=False),
        sa.Column("matched_landmark", sa.String(256), nullable=True),
        sa.Column("geocoding_provider", sa.String(64), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("location", geoalchemy2.Geometry("POINT", srid=4326), nullable=True),
        sa.Column("confidence_score", sa.Float(), nullable=False),
        sa.Column("confidence_category", sa.String(32), nullable=False),
        sa.Column("resolution_method", sa.String(64), nullable=False),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "address_evaluations",
        sa.Column("eval_id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("sample_id", sa.String(32), unique=True, nullable=False),
        sa.Column("category", sa.String(64), nullable=False),
        sa.Column("original_address", sa.Text(), nullable=False),
        sa.Column("ground_truth_lat", sa.Float(), nullable=False),
        sa.Column("ground_truth_lon", sa.Float(), nullable=False),
        sa.Column("predicted_lat", sa.Float(), nullable=True),
        sa.Column("predicted_lon", sa.Float(), nullable=True),
        sa.Column("error_metres", sa.Float(), nullable=True),
        sa.Column("confidence_score", sa.Float(), nullable=False),
        sa.Column("within_100m", sa.Boolean(), nullable=False),
        sa.Column("within_250m", sa.Boolean(), nullable=False),
    )

    op.create_table(
        "h3_cells",
        sa.Column("h3_index", sa.String(16), primary_key=True),
        sa.Column("resolution", sa.SmallInteger(), nullable=False),
        sa.Column("center_lat", sa.Float(), nullable=False),
        sa.Column("center_lon", sa.Float(), nullable=False),
        sa.Column("boundary", geoalchemy2.Geometry("POLYGON", srid=4326), nullable=False),
        sa.Column("zone_label", sa.String(128), nullable=True),
    )

    op.create_table(
        "operational_events",
        sa.Column("event_id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("event_date", sa.Date(), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("demand_multiplier", sa.Float(), nullable=False),
        sa.Column("speed_multiplier", sa.Float(), nullable=False),
    )


def downgrade() -> None:
    for table in (
        "operational_events",
        "h3_cells",
        "address_evaluations",
        "address_records",
        "landmarks",
        "road_segments",
        "traffic_observations",
        "deliveries",
        "orders",
        "riders",
        "hubs",
    ):
        op.drop_table(table)
