"""Delivery performance and COD refusal analytics."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def analyze_deliveries_and_cod(
    orders: pd.DataFrame,
    deliveries: pd.DataFrame,
    hubs: pd.DataFrame,
    figures_dir: Path,
) -> dict[str, Any]:
    """Analyze delivery durations, late rates, and COD refusal drivers."""
    ord_slim = orders[["order_id", "hub_id", "payment_method", "customer_segment", "order_timestamp"]]
    dlv_slim = deliveries[
        ["order_id", "actual_duration_min", "estimated_duration_min", "delivery_outcome", "cod_refused"]
    ]
    df = ord_slim.merge(dlv_slim, on="order_id")
    hub_area_map = dict(zip(hubs["hub_id"], hubs["area_name"], strict=False))
    df["area_name"] = df["hub_id"].map(hub_area_map)
    df["hour"] = df["order_timestamp"].dt.hour
    df["delay_min"] = df["actual_duration_min"] - df["estimated_duration_min"]
    df["is_late"] = df["delivery_outcome"] == "delivered_late"

    completed = df[df["actual_duration_min"].notna()]
    by_area = (
        completed.groupby("area_name", as_index=False)
        .agg(
            deliveries=("order_id", "count"),
            avg_duration_min=("actual_duration_min", "mean"),
            median_duration_min=("actual_duration_min", "median"),
            p90_duration_min=("actual_duration_min", lambda s: float(s.quantile(0.90))),
            late_pct=("is_late", lambda s: round(100.0 * s.mean(), 2)),
        )
        .round(2)
        .sort_values("avg_duration_min", ascending=False)
    )

    # Chart: Delivery Duration by Area
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.barh(by_area["area_name"], by_area["avg_duration_min"], color="#1f77b4", label="Mean")
    ax.scatter(by_area["p90_duration_min"], by_area["area_name"], color="#d62728", zorder=5, label="P90")
    ax.set_title("Delivery Duration by Lahore Area (Mean vs 90th Percentile)")
    ax.set_xlabel("Duration (minutes)")
    ax.legend()
    fig.tight_layout()
    figures_dir.mkdir(parents=True, exist_ok=True)
    fig.savefig(figures_dir / "delivery_duration_by_area.png", dpi=150)
    plt.close(fig)

    # COD Refusal Analysis
    cod_df = df[df["payment_method"] == "COD"].copy()
    cod_by_seg = (
        cod_df.groupby("customer_segment", as_index=False)
        .agg(cod_orders=("order_id", "count"), refusals=("cod_refused", "sum"))
    )
    cod_by_seg["refusal_rate_pct"] = (100.0 * cod_by_seg["refusals"] / cod_by_seg["cod_orders"]).round(2)

    cod_by_hour = (
        cod_df.groupby("hour", as_index=False)
        .agg(cod_orders=("order_id", "count"), refusals=("cod_refused", "sum"))
    )
    cod_by_hour["refusal_rate_pct"] = (100.0 * cod_by_hour["refusals"] / cod_by_hour["cod_orders"]).round(2)

    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.bar(cod_by_seg["customer_segment"], cod_by_seg["refusal_rate_pct"], color="#e377c2")
    ax.set_title("COD Refusal Rate by Synthetic Customer Segment")
    ax.set_xlabel("Customer Behavioural Segment")
    ax.set_ylabel("COD Refusal Rate (%)")
    fig.tight_layout()
    fig.savefig(figures_dir / "cod_refusal_by_segment.png", dpi=150)
    plt.close(fig)

    return {
        "completed_deliveries": int(len(completed)),
        "mean_duration_min": round(float(completed["actual_duration_min"].mean()), 2),
        "median_duration_min": round(float(completed["actual_duration_min"].median()), 2),
        "p90_duration_min": round(float(completed["actual_duration_min"].quantile(0.90)), 2),
        "overall_late_pct": round(float(100.0 * completed["is_late"].mean()), 2),
        "overall_cod_refusal_pct": round(float(100.0 * cod_df["cod_refused"].mean()), 2) if not cod_df.empty else 0.0,
        "by_area": by_area.to_dict(orient="records"),
        "cod_by_segment": cod_by_seg.to_dict(orient="records"),
    }
