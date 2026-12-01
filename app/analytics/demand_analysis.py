"""Order demand & temporal pattern analysis (hourly, weekday/weekend, Ramadan)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def analyze_demand(orders: pd.DataFrame, hubs: pd.DataFrame, figures_dir: Path) -> dict[str, Any]:
    """Analyze temporal and spatial order demand patterns and save charts."""
    df = orders.copy()
    df["hour"] = df["order_timestamp"].dt.hour
    df["date"] = df["order_timestamp"].dt.date
    df["is_weekend"] = df["order_timestamp"].dt.weekday.isin([5, 6])

    hourly = df.groupby(["hour", "is_weekend"], as_index=False)["order_id"].count()
    daily = df.groupby("date", as_index=False)["order_id"].count()
    by_hub = (
        df.groupby("hub_id", as_index=False)["order_id"]
        .count()
        .merge(hubs[["hub_id", "hub_name", "area_name"]], on="hub_id", how="left")
        .sort_values("order_id", ascending=False)
    )

    # Chart 1: Hourly Demand Curve (Weekday vs Weekend)
    fig, ax = plt.subplots(figsize=(9, 5))
    for wk, label, color in [(False, "Weekday", "#1f77b4"), (True, "Weekend", "#ff7f0e")]:
        sub = hourly[hourly["is_weekend"] == wk]
        n_days = max(df[df["is_weekend"] == wk]["date"].nunique(), 1)
        ax.plot(sub["hour"], sub["order_id"] / n_days, marker="o", label=label, color=color)
    ax.axvspan(11.5, 14.5, color="#ffeeba", alpha=0.35, label="Lunch Peak")
    ax.axvspan(18.5, 22.5, color="#f5c6cb", alpha=0.35, label="Dinner Peak")
    ax.set_title("RaftarExpress Average Hourly Order Demand (Weekday vs Weekend)")
    ax.set_xlabel("Hour of Day (PKT)")
    ax.set_ylabel("Mean Orders per Hour")
    ax.set_xticks(range(0, 24, 2))
    ax.legend()
    fig.tight_layout()
    figures_dir.mkdir(parents=True, exist_ok=True)
    fig.savefig(figures_dir / "hourly_demand_weekday_vs_weekend.png", dpi=150)
    plt.close(fig)

    # Chart 2: Daily Order Volume Trend
    fig, ax = plt.subplots(figsize=(10, 4.5))
    ax.plot(pd.to_datetime(daily["date"]), daily["order_id"], color="#2ca02c", linewidth=1.8)
    ax.set_title("Daily Order Volume Across Simulation Window")
    ax.set_xlabel("Date")
    ax.set_ylabel("Total Daily Orders")
    fig.tight_layout()
    fig.savefig(figures_dir / "daily_order_volume.png", dpi=150)
    plt.close(fig)

    peak_hour = int(df.groupby("hour")["order_id"].count().idxmax())
    return {
        "total_orders": int(len(df)),
        "peak_hour_pkt": peak_hour,
        "top_hub": by_hub.iloc[0]["hub_name"] if not by_hub.empty else None,
        "top_hub_orders": int(by_hub.iloc[0]["order_id"]) if not by_hub.empty else 0,
        "lowest_hub": by_hub.iloc[-1]["hub_name"] if not by_hub.empty else None,
        "hub_distribution": by_hub.to_dict(orient="records"),
    }
