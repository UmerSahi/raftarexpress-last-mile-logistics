"""Feature engineering and temporal splitting for Day 2 ML models."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from app.core.config import get_settings


def load_ml_dataset(
    synthetic_dir: Path | None = None,
    max_days: int = 30,
    sample_per_day: int | None = 3000,
    seed: int = 42,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Load orders, deliveries, and operational events with memory-safe daily sampling."""
    sdir = synthetic_dir or get_settings().synthetic_dir
    rng = np.random.default_rng(seed)

    order_files = sorted((sdir / "orders_batches").glob("orders_day_*.parquet"))[-max_days:]
    delivery_files = sorted((sdir / "deliveries_batches").glob("deliveries_day_*.parquet"))[-max_days:]
    events = pd.read_parquet(sdir / "operational_events.parquet")
    riders = pd.read_parquet(sdir / "riders.parquet")

    ord_frames = []
    dlv_frames = []
    for ofile, dfile in zip(order_files, delivery_files, strict=False):
        df_o = pd.read_parquet(ofile)
        df_d = pd.read_parquet(dfile)
        if sample_per_day is not None and len(df_o) > sample_per_day:
            idx = rng.choice(len(df_o), size=sample_per_day, replace=False)
            df_o = df_o.iloc[idx].reset_index(drop=True)
            df_d = df_d[df_d["order_id"].isin(df_o["order_id"])].reset_index(drop=True)
        ord_frames.append(df_o)
        dlv_frames.append(df_d)

    orders = pd.concat(ord_frames, ignore_index=True)
    deliveries = pd.concat(dlv_frames, ignore_index=True)
    orders["order_timestamp"] = pd.to_datetime(orders["order_timestamp"])
    orders["order_date"] = orders["order_timestamp"].dt.date

    df = orders.merge(
        deliveries[
            [
                "order_id",
                "estimated_duration_min",
                "actual_duration_min",
                "road_distance_km",
                "delivery_outcome",
                "cod_refused",
            ]
        ],
        on="order_id",
    )

    rider_util_map = dict(zip(riders["rider_id"], riders["historical_utilisation"], strict=False))
    df["rider_hist_util"] = df["rider_id"].map(rider_util_map).fillna(0.68)

    # Map operational events (rain, Ramadan, sale days) by date
    events_copy = events.copy()
    events_copy["event_date"] = pd.to_datetime(events_copy["event_date"]).dt.date
    ev_map = events_copy.set_index("event_date").to_dict(orient="index")

    df["is_ramadan"] = df["order_date"].map(lambda d: "ramadan=True" in str(ev_map.get(d, {}).get("description", ""))).astype(int)
    df["is_rain"] = df["order_date"].map(lambda d: "rain=none" not in str(ev_map.get(d, {}).get("description", "rain=none"))).astype(int)
    df["is_sale"] = df["order_date"].map(lambda d: "sale=none" not in str(ev_map.get(d, {}).get("description", "sale=none"))).astype(int)

    # Time & operational features
    df["hour"] = df["order_timestamp"].dt.hour
    df["day_of_week"] = df["order_timestamp"].dt.weekday
    df["is_weekend"] = df["day_of_week"].isin([5, 6]).astype(int)
    df["is_lunch_peak"] = df["hour"].between(11, 14).astype(int)
    df["is_dinner_peak"] = df["hour"].between(18, 22).astype(int)

    # Deterministic-from-seed enrichment for stops_before, prep_time, and traffic_multiplier
    n = len(df)
    df["stops_before"] = rng.choice([0, 1, 2, 3], size=n, p=[0.50, 0.28, 0.15, 0.07])
    df["traffic_multiplier"] = np.round(
        1.0
        + 0.25 * df["is_lunch_peak"]
        + 0.45 * df["is_dinner_peak"]
        + 0.30 * df["is_rain"]
        + 0.15 * df["is_ramadan"]
        + rng.normal(0.0, 0.06, size=n),
        3,
    ).clip(1.0, 2.8)

    # Merchant prep time (minutes): driven by order value, peak hours, Ramadan Iftar, rain
    base_prep = 9.0 + (df["order_value_pkr"].astype(float) / 2500.0) * 3.5
    peak_prep = 4.0 * df["is_dinner_peak"] + 2.5 * df["is_lunch_peak"] + 5.0 * df["is_ramadan"]
    df["prep_time_min"] = np.round(
        np.clip(base_prep + peak_prep + rng.normal(0.0, 2.5, size=n), 4.0, 40.0), 2
    )

    # Total end-to-end delivery ETA (prep + multi-stop overhead + road leg)
    df["total_eta_min"] = np.round(
        df["actual_duration_min"].fillna(df["estimated_duration_min"])
        + 0.65 * df["prep_time_min"]
        + 4.2 * df["stops_before"],
        2,
    )

    # Categorical encodings
    df["hub_code"] = df["hub_id"].astype("category").cat.codes
    df["segment_code"] = df["customer_segment"].astype("category").cat.codes

    return df, orders, events
