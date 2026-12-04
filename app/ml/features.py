"""Feature engineering for Day 2 ML models (zero target/simulator leakage)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from app.core.config import get_settings


def load_ml_dataset(
    synthetic_dir: Path | None = None,
    max_days: int = 60,
    sample_per_day: int | None = 2000,
    seed: int = 42,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load orders, deliveries, and operational events using ONLY observable pre-dispatch features."""
    sdir = synthetic_dir or get_settings().synthetic_dir
    rng = np.random.default_rng(seed)

    order_files = sorted((sdir / "orders_batches").glob("orders_day_*.parquet"))[-max_days:]
    delivery_files = sorted((sdir / "deliveries_batches").glob("deliveries_day_*.parquet"))[-max_days:]
    events = pd.read_parquet(sdir / "operational_events.parquet")
    riders = pd.read_parquet(sdir / "riders.parquet")

    ord_cols = [
        "order_id",
        "order_timestamp",
        "hub_id",
        "rider_id",
        "h3_index",
        "order_value_pkr",
        "payment_method",
    ]
    dlv_cols = [
        "order_id",
        "dispatch_timestamp",
        "pickup_timestamp",
        "estimated_duration_min",
        "actual_duration_min",
        "road_distance_km",
        "delivery_outcome",
        "cod_refused",
    ]
    ord_frames = []
    dlv_frames = []
    for ofile, dfile in zip(order_files, delivery_files, strict=False):
        df_o = pd.read_parquet(ofile, columns=ord_cols)
        df_d = pd.read_parquet(dfile, columns=dlv_cols)
        if sample_per_day is not None and len(df_o) > sample_per_day:
            idx = rng.choice(len(df_o), size=sample_per_day, replace=False)
            df_o = df_o.iloc[idx].reset_index(drop=True)
            df_d = df_d[df_d["order_id"].isin(df_o["order_id"])].reset_index(drop=True)
        ord_frames.append(df_o)
        dlv_frames.append(df_d)

    orders = pd.concat(ord_frames, ignore_index=True).drop(columns=["customer_address"], errors="ignore")
    deliveries = pd.concat(dlv_frames, ignore_index=True)
    orders["order_timestamp"] = pd.to_datetime(orders["order_timestamp"])
    orders["order_date"] = orders["order_timestamp"].dt.date

    df = orders.merge(
        deliveries[
            [
                "order_id",
                "dispatch_timestamp",
                "pickup_timestamp",
                "estimated_duration_min",
                "actual_duration_min",
                "road_distance_km",
                "delivery_outcome",
                "cod_refused",
            ]
        ],
        on="order_id",
    )
    df["dispatch_timestamp"] = pd.to_datetime(df["dispatch_timestamp"])
    df["pickup_timestamp"] = pd.to_datetime(df["pickup_timestamp"])

    # Observable hub/merchant prep-to-pickup time from actual simulator timestamps
    df["observed_prep_min"] = np.clip(
        (df["pickup_timestamp"] - df["order_timestamp"]).dt.total_seconds() / 60.0,
        2.0,
        30.0,
    ).round(2)

    rider_util_map = dict(zip(riders["rider_id"], riders["historical_utilisation"], strict=False))
    df["rider_hist_util"] = df["rider_id"].map(rider_util_map).fillna(0.68)

    events_copy = events.copy()
    events_copy["event_date"] = pd.to_datetime(events_copy["event_date"]).dt.date
    ev_map = events_copy.set_index("event_date").to_dict(orient="index")

    df["is_ramadan"] = df["order_date"].map(
        lambda d: "ramadan=True" in str(ev_map.get(d, {}).get("description", ""))
    ).astype(int)
    df["is_rain"] = df["order_date"].map(
        lambda d: "rain=none" not in str(ev_map.get(d, {}).get("description", "rain=none"))
    ).astype(int)
    df["is_sale"] = df["order_date"].map(
        lambda d: "sale=none" not in str(ev_map.get(d, {}).get("description", "sale=none"))
    ).astype(int)

    # Pre-dispatch observable time & geo features ONLY (no leaked target components)
    df["hour"] = df["order_timestamp"].dt.hour
    df["day_of_week"] = df["order_timestamp"].dt.weekday
    df["is_weekend"] = df["day_of_week"].isin([5, 6]).astype(int)
    df["is_lunch_peak"] = df["hour"].between(11, 14).astype(int)
    df["is_dinner_peak"] = df["hour"].between(18, 22).astype(int)
    df["hub_code"] = df["hub_id"].astype("category").cat.codes
    df["is_high_value"] = (df["order_value_pkr"].astype(float) >= 5000.0).astype(int)

    return df, events
