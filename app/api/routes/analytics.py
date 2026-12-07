"""Analytics API endpoints serving EDA metrics and H3 hotspot insights."""

import json
from typing import Any

import pandas as pd
from fastapi import APIRouter, HTTPException, Query

from app.analytics.hotspot_analysis import detect_hotspots
from app.api.schemas import AnalyticsSummaryResponse
from app.core.config import get_settings

router = APIRouter(prefix="/analytics", tags=["Analytics"])


def _load_eda_summary() -> dict[str, Any]:
    path = get_settings().reports_dir / "metrics" / "eda_summary.json"
    if not path.exists():
        raise HTTPException(
            status_code=404,
            detail="EDA metrics not generated yet. Run `python -m scripts.run_eda` first.",
        )
    return json.loads(path.read_text(encoding="utf-8"))


def _load_h3_metrics() -> pd.DataFrame:
    path = get_settings().reports_dir / "metrics" / "h3_cell_metrics.csv"
    if not path.exists():
        raise HTTPException(
            status_code=404,
            detail="H3 metrics not generated yet. Run `python -m scripts.run_eda` first.",
        )
    return pd.read_csv(path)


@router.get("/orders", response_model=AnalyticsSummaryResponse)
def get_order_analytics() -> AnalyticsSummaryResponse:
    summary = _load_eda_summary()
    return AnalyticsSummaryResponse(status="ok", data=summary["demand"])


@router.get("/delivery-performance", response_model=AnalyticsSummaryResponse)
def get_delivery_performance() -> AnalyticsSummaryResponse:
    summary = _load_eda_summary()
    return AnalyticsSummaryResponse(status="ok", data=summary["delivery_and_cod"])


@router.get("/hotspots", response_model=AnalyticsSummaryResponse)
def get_hotspots(min_orders: int = Query(default=30, ge=1, le=5000)) -> AnalyticsSummaryResponse:
    h3_df = _load_h3_metrics()
    return AnalyticsSummaryResponse(status="ok", data=detect_hotspots(h3_df, min_orders=min_orders))


@router.get("/rider-utilisation", response_model=AnalyticsSummaryResponse)
def get_rider_utilisation() -> AnalyticsSummaryResponse:
    summary = _load_eda_summary()
    return AnalyticsSummaryResponse(status="ok", data=summary["riders"])


@router.get("/supply-demand", response_model=AnalyticsSummaryResponse)
def get_supply_demand() -> AnalyticsSummaryResponse:
    h3_df = _load_h3_metrics()
    top_understaffed = (
        h3_df[h3_df["orders_count"] >= 10]
        .sort_values("supply_demand_ratio", ascending=True)
        .head(20)
        .to_dict(orient="records")
    )
    return AnalyticsSummaryResponse(
        status="ok",
        data={
            "total_h3_cells": int(len(h3_df)),
            "mean_supply_demand_ratio": round(float(h3_df["supply_demand_ratio"].mean()), 4),
            "understaffed_top_20": top_understaffed,
        },
    )


@router.get("/day2", response_model=AnalyticsSummaryResponse)
def get_day2_evaluation() -> AnalyticsSummaryResponse:
    """Return Day 2 ML evaluation metrics (ETA, Demand, COD Risk, Prep-Time)."""
    path = get_settings().reports_dir / "metrics" / "day2_evaluation.json"
    if not path.exists():
        raise HTTPException(
            status_code=404,
            detail="Day 2 metrics not generated yet. Run `python -m scripts.run_day2_models` first.",
        )
    return AnalyticsSummaryResponse(status="ok", data=json.loads(path.read_text(encoding="utf-8")))


@router.get("/address-benchmark", response_model=AnalyticsSummaryResponse)
def get_address_benchmark() -> AnalyticsSummaryResponse:
    """Return 200-address synthetic benchmark evaluation metrics."""
    path = get_settings().reports_dir / "address_evaluation" / "address_evaluation_metrics.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Address benchmark metrics not found.")
    return AnalyticsSummaryResponse(status="ok", data=json.loads(path.read_text(encoding="utf-8")))


@router.get("/series", response_model=AnalyticsSummaryResponse)
def get_order_time_series() -> AnalyticsSummaryResponse:
    """Return daily and hourly order series (cached to JSON for fast UI rendering)."""
    settings = get_settings()
    cache_path = settings.reports_dir / "metrics" / "time_series_summary.json"
    if cache_path.exists():
        return AnalyticsSummaryResponse(status="ok", data=json.loads(cache_path.read_text(encoding="utf-8")))

    order_files = sorted((settings.synthetic_dir / "orders_batches").glob("orders_day_*.parquet"))
    if not order_files:
        raise HTTPException(status_code=404, detail="No synthetic order batches found.")

    frames = [pd.read_parquet(f, columns=["order_timestamp", "order_id"]) for f in order_files]
    df = pd.concat(frames, ignore_index=True)
    df["order_timestamp"] = pd.to_datetime(df["order_timestamp"])
    daily = (
        df.assign(date=df["order_timestamp"].dt.date.astype(str))
        .groupby("date", as_index=False)["order_id"]
        .count()
        .rename(columns={"order_id": "orders"})
        .sort_values("date")
    )
    hourly = (
        df.assign(hour=df["order_timestamp"].dt.hour)
        .groupby("hour", as_index=False)["order_id"]
        .count()
        .rename(columns={"order_id": "orders"})
        .sort_values("hour")
    )
    payload = {
        "daily": daily.to_dict(orient="records"),
        "hourly": hourly.to_dict(orient="records"),
    }
    cache_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return AnalyticsSummaryResponse(status="ok", data=payload)


@router.get("/straight-vs-road", response_model=AnalyticsSummaryResponse)
def get_straight_vs_road_summary() -> AnalyticsSummaryResponse:
    """Return 550-OD-pair straight-line vs road-distance summary."""
    path = get_settings().reports_dir / "metrics" / "straight_vs_road_summary.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Straight-vs-road summary not found.")
    return AnalyticsSummaryResponse(status="ok", data=json.loads(path.read_text(encoding="utf-8")))


@router.get("/day3", response_model=AnalyticsSummaryResponse)
def get_day3_vrp() -> AnalyticsSummaryResponse:
    """Return Day 3 VRP optimization benchmarks, rolling horizon, and trade-offs."""
    path = get_settings().reports_dir / "metrics" / "day3_vrp_evaluation.json"
    if not path.exists():
        raise HTTPException(
            status_code=404,
            detail="Day 3 VRP metrics not found. Run `python -m scripts.run_day3_vrp` first.",
        )
    return AnalyticsSummaryResponse(status="ok", data=json.loads(path.read_text(encoding="utf-8")))


@router.get("/day4", response_model=AnalyticsSummaryResponse)
def get_day4_sim_rl() -> AnalyticsSummaryResponse:
    """Return Day 4 Digital Twin 10-day policy benchmark & PPO RL evaluation."""
    path = get_settings().reports_dir / "metrics" / "day4_sim_rl.json"
    if not path.exists():
        raise HTTPException(
            status_code=404,
            detail="Day 4 metrics not found. Run `python -m scripts.run_day4_sim_rl` first.",
        )
    return AnalyticsSummaryResponse(status="ok", data=json.loads(path.read_text(encoding="utf-8")))


@router.get("/day5", response_model=AnalyticsSummaryResponse)
def get_day5_capstone() -> AnalyticsSummaryResponse:
    """Return Day 5 real-time load test, financial impact (PKR), and A/B test design."""
    path = get_settings().reports_dir / "metrics" / "day5_capstone.json"
    if not path.exists():
        raise HTTPException(
            status_code=404,
            detail="Day 5 capstone metrics not found. Run `python -m scripts.run_day5_capstone` first.",
        )
    return AnalyticsSummaryResponse(status="ok", data=json.loads(path.read_text(encoding="utf-8")))
