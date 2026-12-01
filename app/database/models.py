"""SQLAlchemy 2.0 + GeoAlchemy2 ORM models for RaftarExpress (SRID 4326)."""

from datetime import date, datetime

from geoalchemy2 import Geometry
from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


class Hub(Base):
    """Fulfillment hub in Lahore."""

    __tablename__ = "hubs"

    hub_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    hub_name: Mapped[str] = mapped_column(String(128), nullable=False)
    area_name: Mapped[str] = mapped_column(String(128), nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    location: Mapped[object] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326, spatial_index=True), nullable=False
    )
    h3_index: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    operational_capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    open_hour: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=7)
    close_hour: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=23)

    riders: Mapped[list["Rider"]] = relationship(back_populates="hub")
    orders: Mapped[list["Order"]] = relationship(back_populates="hub")


class Rider(Base):
    """Last-mile delivery rider."""

    __tablename__ = "riders"

    rider_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    hub_id: Mapped[str] = mapped_column(ForeignKey("hubs.hub_id"), nullable=False, index=True)
    vehicle_type: Mapped[str] = mapped_column(String(32), nullable=False)
    shift_name: Mapped[str] = mapped_column(String(32), nullable=False)
    shift_start_hour: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    shift_end_hour: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    is_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    historical_utilisation: Mapped[float] = mapped_column(Float, nullable=False)
    home_latitude: Mapped[float] = mapped_column(Float, nullable=False)
    home_longitude: Mapped[float] = mapped_column(Float, nullable=False)
    location: Mapped[object] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326, spatial_index=True), nullable=False
    )
    h3_index: Mapped[str] = mapped_column(String(16), nullable=False, index=True)

    hub: Mapped["Hub"] = relationship(back_populates="riders")
    orders: Mapped[list["Order"]] = relationship(back_populates="rider")


class Order(Base):
    """Customer delivery order."""

    __tablename__ = "orders"
    __table_args__ = (
        Index("ix_orders_timestamp_status", "order_timestamp", "delivery_status"),
        Index("ix_orders_h3_timestamp", "h3_index", "order_timestamp"),
    )

    order_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    order_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    customer_address: Mapped[str] = mapped_column(Text, nullable=False)
    customer_segment: Mapped[str] = mapped_column(String(32), nullable=False)
    dest_latitude: Mapped[float] = mapped_column(Float, nullable=False)
    dest_longitude: Mapped[float] = mapped_column(Float, nullable=False)
    destination: Mapped[object] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326, spatial_index=True), nullable=False
    )
    hub_id: Mapped[str] = mapped_column(ForeignKey("hubs.hub_id"), nullable=False, index=True)
    rider_id: Mapped[str | None] = mapped_column(ForeignKey("riders.rider_id"), nullable=True, index=True)
    order_value_pkr: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    payment_method: Mapped[str] = mapped_column(String(16), nullable=False)
    cod_amount_pkr: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    h3_index: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    delivery_status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)

    hub: Mapped["Hub"] = relationship(back_populates="orders")
    rider: Mapped["Rider | None"] = relationship(back_populates="orders")
    delivery: Mapped["Delivery | None"] = relationship(back_populates="order", uselist=False)


class Delivery(Base):
    """Execution record for an order delivery."""

    __tablename__ = "deliveries"
    __table_args__ = (
        Index("ix_deliveries_outcome_cod", "delivery_outcome", "cod_refused"),
    )

    delivery_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    order_id: Mapped[str] = mapped_column(
        ForeignKey("orders.order_id"), unique=True, nullable=False, index=True
    )
    rider_id: Mapped[str] = mapped_column(ForeignKey("riders.rider_id"), nullable=False, index=True)
    dispatch_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    pickup_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    delivery_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    estimated_duration_min: Mapped[float] = mapped_column(Float, nullable=False)
    actual_duration_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    road_distance_km: Mapped[float] = mapped_column(Float, nullable=False)
    delivery_outcome: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    failure_reason: Mapped[str | None] = mapped_column(String(128), nullable=True)
    cod_refused: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)

    order: Mapped["Order"] = relationship(back_populates="delivery")


class TrafficObservation(Base):
    """Hourly spatial traffic and weather observation."""

    __tablename__ = "traffic_observations"
    __table_args__ = (
        Index("ix_traffic_h3_time", "h3_index", "observed_at"),
    )

    observation_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    h3_index: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    traffic_multiplier: Mapped[float] = mapped_column(Float, nullable=False)
    weather_condition: Mapped[str] = mapped_column(String(32), nullable=False)
    congestion_category: Mapped[str] = mapped_column(String(32), nullable=False)


class RoadSegment(Base):
    """Extracted OpenStreetMap drivable road segment."""

    __tablename__ = "road_segments"

    segment_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    osmid: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
    u_node: Mapped[int] = mapped_column(BigInteger, nullable=False)
    v_node: Mapped[int] = mapped_column(BigInteger, nullable=False)
    name: Mapped[str | None] = mapped_column(String(256), nullable=True)
    highway_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    length_m: Mapped[float] = mapped_column(Float, nullable=False)
    speed_kph: Mapped[float] = mapped_column(Float, nullable=False)
    travel_time_s: Mapped[float] = mapped_column(Float, nullable=False)
    geometry: Mapped[object] = mapped_column(
        Geometry(geometry_type="LINESTRING", srid=4326, spatial_index=True), nullable=False
    )


class Landmark(Base):
    """Lahore OSM landmark reference record."""

    __tablename__ = "landmarks"

    landmark_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(256), nullable=False, index=True)
    normalized_name: Mapped[str] = mapped_column(String(256), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    location: Mapped[object] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326, spatial_index=True), nullable=False
    )
    h3_index: Mapped[str] = mapped_column(String(16), nullable=False, index=True)


class AddressRecord(Base):
    """Processed address intelligence record."""

    __tablename__ = "address_records"

    record_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    original_address: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_address: Mapped[str] = mapped_column(Text, nullable=False)
    parsed_components: Mapped[dict] = mapped_column(JSONB, nullable=False)
    matched_landmark: Mapped[str | None] = mapped_column(String(256), nullable=True)
    geocoding_provider: Mapped[str] = mapped_column(String(64), nullable=False)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    location: Mapped[object | None] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326, spatial_index=True), nullable=True
    )
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False)
    confidence_category: Mapped[str] = mapped_column(String(32), nullable=False)
    resolution_method: Mapped[str] = mapped_column(String(64), nullable=False)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AddressEvaluation(Base):
    """200-address synthetic evaluation benchmark result."""

    __tablename__ = "address_evaluations"

    eval_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    sample_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    original_address: Mapped[str] = mapped_column(Text, nullable=False)
    ground_truth_lat: Mapped[float] = mapped_column(Float, nullable=False)
    ground_truth_lon: Mapped[float] = mapped_column(Float, nullable=False)
    predicted_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    predicted_lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    error_metres: Mapped[float | None] = mapped_column(Float, nullable=True)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False)
    within_100m: Mapped[bool] = mapped_column(Boolean, nullable=False)
    within_250m: Mapped[bool] = mapped_column(Boolean, nullable=False)


class H3Cell(Base):
    """H3 spatial cell registry."""

    __tablename__ = "h3_cells"

    h3_index: Mapped[str] = mapped_column(String(16), primary_key=True)
    resolution: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    center_lat: Mapped[float] = mapped_column(Float, nullable=False)
    center_lon: Mapped[float] = mapped_column(Float, nullable=False)
    boundary: Mapped[object] = mapped_column(
        Geometry(geometry_type="POLYGON", srid=4326, spatial_index=True), nullable=False
    )
    zone_label: Mapped[str | None] = mapped_column(String(128), nullable=True)


class OperationalEvent(Base):
    """Calendar operational events (Ramadan, rain, flash sales)."""

    __tablename__ = "operational_events"

    event_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    event_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    demand_multiplier: Mapped[float] = mapped_column(Float, nullable=False)
    speed_multiplier: Mapped[float] = mapped_column(Float, nullable=False)
