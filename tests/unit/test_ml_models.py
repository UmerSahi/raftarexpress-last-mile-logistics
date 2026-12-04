"""Unit tests for leak-free Day 2 ML & Forecasting models."""

from __future__ import annotations

from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd
from app.ml.cod_risk import recommend_cod_action, train_and_evaluate_cod_risk
from app.ml.demand_forecast import compute_wape, train_and_evaluate_demand_forecast
from app.ml.eta_model import (
    format_customer_eta_range,
    train_and_evaluate_eta,
    update_eta_live,
)
from app.ml.prep_time import train_and_evaluate_prep_time


def _make_synthetic_ml_frame(n: int = 800, seed: int = 42) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    base = datetime(2026, 9, 1, 0, 0, 0)
    ts = [base + timedelta(hours=int(i // 8), minutes=int((i % 8) * 7)) for i in range(n)]
    road_km = rng.uniform(1.0, 12.0, size=n)
    est = 6.0 + (road_km / 26.0) * 60.0
    prep = rng.uniform(4.0, 14.0, size=n)
    is_dinner = np.array([int(18 <= t.hour <= 22) for t in ts])
    is_rain = rng.choice([0, 1], size=n, p=[0.8, 0.2])
    actual_dur = est * (1.0 + 0.55 * is_dinner + 0.35 * is_rain) + rng.normal(0.0, 1.5, size=n)
    order_val = rng.uniform(500.0, 9000.0, size=n)
    cod_refused = (order_val > 5500.0) & (rng.random(n) < 0.35)

    df = pd.DataFrame(
        {
            "order_id": [f"O-{i}" for i in range(n)],
            "order_timestamp": ts,
            "hub_id": ["HUB-LHR-01" if i % 2 == 0 else "HUB-LHR-02" for i in range(n)],
            "h3_index": ["8828308281fffff" if i % 2 == 0 else "8828308283fffff" for i in range(n)],
            "road_distance_km": road_km,
            "estimated_duration_min": est,
            "actual_duration_min": actual_dur,
            "observed_prep_min": prep,
            "hour": [t.hour for t in ts],
            "day_of_week": [t.weekday() for t in ts],
            "is_weekend": [int(t.weekday() >= 5) for t in ts],
            "is_lunch_peak": [int(11 <= t.hour <= 14) for t in ts],
            "is_dinner_peak": is_dinner,
            "is_ramadan": np.zeros(n, dtype=int),
            "is_rain": is_rain,
            "is_high_value": (order_val >= 5000.0).astype(int),
            "rider_hist_util": rng.uniform(0.5, 0.9, size=n),
            "hub_code": rng.integers(0, 5, size=n),
            "order_value_pkr": order_val,
            "payment_method": ["COD"] * n,
            "cod_refused": cod_refused,
        }
    )

    dates = sorted({t.date() for t in ts})
    events = pd.DataFrame(
        {
            "event_date": dates,
            "description": ["rain=none, sale=none, ramadan=False"] * len(dates),
            "demand_multiplier": [1.0] * len(dates),
        }
    )
    return df, df[["order_id", "order_timestamp", "h3_index"]], events


def test_eta_models_and_live_updates() -> None:
    df, _, _ = _make_synthetic_ml_frame(800)
    res = train_and_evaluate_eta(df)
    assert len(res["model_comparison"]) == 4
    osrm_mae = res["model_comparison"][0]["mae_min"]
    lgb_mae = res["model_comparison"][2]["mae_min"]
    assert lgb_mae < osrm_mae

    msg = format_customer_eta_range(32.5, 38.2)
    assert msg.customer_range_msg == "30–40 min"
    live = update_eta_live(2.5, 10.0, 1.2, 1, prep_completed=True)
    assert live.p90_min >= live.p50_min


def test_demand_forecast_and_wape() -> None:
    assert compute_wape(np.array([10.0, 20.0]), np.array([12.0, 18.0])) == 13.33
    rows = []
    base = datetime(2026, 9, 1, 0, 0, 0)
    for d in range(12):
        for h in range(24):
            for c in ("cellA", "cellB"):
                for k in range(3 if 18 <= h <= 21 else 1):
                    rows.append({"order_id": f"{d}-{h}-{c}-{k}", "order_timestamp": base + timedelta(days=d, hours=h), "h3_index": c})
    orders = pd.DataFrame(rows)
    events = pd.DataFrame(
        {
            "event_date": [date(2026, 9, 1) + timedelta(days=d) for d in range(12)],
            "description": ["rain=none, sale=none, ramadan=False"] * 12,
            "demand_multiplier": [1.0] * 12,
        }
    )
    res = train_and_evaluate_demand_forecast(orders, events, min_cell_orders=5)
    assert "overall" in res["wape_comparison"]


def test_cod_risk_and_prep_time() -> None:
    assert recommend_cod_action(0.20)["risk_tier"] == "Critical"
    assert recommend_cod_action(0.02)["risk_tier"] == "Low"

    df, _, _ = _make_synthetic_ml_frame(500)
    cod_res = train_and_evaluate_cod_risk(df)
    assert 0.0 <= cod_res["pr_auc"] <= 1.0
    assert len(cod_res["top_shap_features"]) > 0

    prep_res = train_and_evaluate_prep_time(df)
    assert prep_res["wait_saved_per_order_min"] >= 0.0
