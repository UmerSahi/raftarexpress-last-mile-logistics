"""Load synthetic logistics datasets (from Parquet batches or PostgreSQL)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from app.core.config import get_settings


def load_logistics_data(synthetic_dir: Path | None = None) -> dict[str, pd.DataFrame]:
    """Load hubs, riders, orders, deliveries, and operational events into DataFrames."""
    sdir = synthetic_dir or get_settings().synthetic_dir
    hubs = pd.read_parquet(sdir / "hubs.parquet")
    riders = pd.read_parquet(sdir / "riders.parquet")
    events = pd.read_parquet(sdir / "operational_events.parquet")

    order_files = sorted((sdir / "orders_batches").glob("orders_day_*.parquet"))
    delivery_files = sorted((sdir / "deliveries_batches").glob("deliveries_day_*.parquet"))
    orders = pd.concat([pd.read_parquet(f) for f in order_files], ignore_index=True)
    deliveries = pd.concat([pd.read_parquet(f) for f in delivery_files], ignore_index=True)

    orders["order_timestamp"] = pd.to_datetime(orders["order_timestamp"])
    deliveries["dispatch_timestamp"] = pd.to_datetime(deliveries["dispatch_timestamp"])
    deliveries["pickup_timestamp"] = pd.to_datetime(deliveries["pickup_timestamp"])
    deliveries["delivery_timestamp"] = pd.to_datetime(deliveries["delivery_timestamp"])

    return {
        "hubs": hubs,
        "riders": riders,
        "orders": orders,
        "deliveries": deliveries,
        "events": events,
    }
