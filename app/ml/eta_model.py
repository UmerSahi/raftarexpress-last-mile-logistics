"""Task 1 & 2: ETA Point Prediction (OSRM vs LR, LightGBM, XGBoost) & Quantile Confidence Intervals."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, root_mean_squared_error

ETA_FEATURES = [
    "road_distance_km",
    "estimated_duration_min",
    "hour",
    "day_of_week",
    "is_weekend",
    "is_lunch_peak",
    "is_dinner_peak",
    "is_ramadan",
    "is_rain",
    "traffic_multiplier",
    "prep_time_min",
    "rider_hist_util",
    "stops_before",
    "hub_code",
]


@dataclass(frozen=True)
class LiveETAUpdate:
    """Customer-facing ETA range and live recalculated update."""

    p50_min: float
    p90_min: float
    customer_range_msg: str
    confidence_level: str


def format_customer_eta_range(p50: float, p90: float) -> LiveETAUpdate:
    """Format P50/P90 predictions into a clean 5-minute bracketed customer message."""
    low = max(5, int(5 * round(p50 / 5.0)))
    high = max(low + 5, int(5 * np.ceil(p90 / 5.0)))
    spread = high - low
    conf = "High" if spread <= 10 else ("Medium" if spread <= 15 else "Low")
    return LiveETAUpdate(
        p50_min=round(float(p50), 1),
        p90_min=round(float(p90), 1),
        customer_range_msg=f"{low}–{high} min",
        confidence_level=conf,
    )


def update_eta_live(
    remaining_km: float,
    elapsed_min: float,
    traffic_multiplier: float,
    stops_remaining: int,
    prep_completed: bool,
    remaining_prep_min: float = 0.0,
) -> LiveETAUpdate:
    """Recalculate remaining + total ETA range live as the order progresses."""
    travel_p50 = (remaining_km / 25.0) * 60.0 * traffic_multiplier
    prep_rem = 0.0 if prep_completed else max(0.0, remaining_prep_min)
    rem_p50 = travel_p50 + prep_rem + 4.0 * stops_remaining
    rem_p90 = rem_p50 * 1.25 + 3.0
    return format_customer_eta_range(elapsed_min + rem_p50, elapsed_min + rem_p90)


def _within_5_min_pct(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    return round(float(100.0 * np.mean(np.abs(y_true - y_pred) <= 5.0)), 2)


def train_and_evaluate_eta(df: pd.DataFrame) -> dict[str, Any]:
    """Train OSRM baseline, LinearRegression, LightGBM, XGBoost, and Quantile P10/P50/P90."""
    valid = df[df["actual_duration_min"].notna()].sort_values("order_timestamp").reset_index(drop=True)
    split_idx = int(len(valid) * 0.80)
    train_df = valid.iloc[:split_idx]
    test_df = valid.iloc[split_idx:]

    X_train = train_df[ETA_FEATURES]
    y_train = train_df["total_eta_min"].to_numpy()
    X_test = test_df[ETA_FEATURES]
    y_test = test_df["total_eta_min"].to_numpy()

    # 1. OSRM baseline (raw road travel estimate without prep/stops/traffic adjustments)
    osrm_pred = test_df["estimated_duration_min"].to_numpy()

    # 2. Linear Regression
    lr = LinearRegression()
    lr.fit(X_train, y_train)
    lr_pred = lr.predict(X_test)

    # 3. LightGBM Point Regressor
    lgb_model = lgb.LGBMRegressor(
        n_estimators=200,
        learning_rate=0.06,
        num_leaves=31,
        random_state=42,
        verbose=-1,
    )
    lgb_model.fit(X_train, y_train)
    lgb_pred = lgb_model.predict(X_test)

    # 4. XGBoost Point Regressor
    xgb_model = xgb.XGBRegressor(
        n_estimators=200,
        learning_rate=0.06,
        max_depth=6,
        random_state=42,
        n_jobs=4,
        verbosity=0,
    )
    xgb_model.fit(X_train, y_train)
    xgb_pred = xgb_model.predict(X_test)

    model_comparison = []
    for name, preds in [
        ("OSRM Baseline", osrm_pred),
        ("Linear Regression", lr_pred),
        ("LightGBM", lgb_pred),
        ("XGBoost", xgb_pred),
    ]:
        model_comparison.append(
            {
                "model": name,
                "mae_min": round(float(mean_absolute_error(y_test, preds)), 3),
                "rmse_min": round(float(root_mean_squared_error(y_test, preds)), 3),
                "within_5min_pct": _within_5_min_pct(y_test, preds),
            }
        )

    # Task 2: Quantile Regression (P10, P50, P90)
    quantiles: dict[str, np.ndarray] = {}
    for q, label in [(0.10, "p10"), (0.50, "p50"), (0.90, "p90")]:
        q_model = lgb.LGBMRegressor(
            objective="quantile",
            alpha=q,
            n_estimators=200,
            learning_rate=0.06,
            num_leaves=31,
            random_state=42,
            verbose=-1,
        )
        q_model.fit(X_train, y_train)
        quantiles[label] = np.asarray(q_model.predict(X_test), dtype=float)

    # Enforce monotonic quantiles
    p10 = np.minimum(quantiles["p10"], quantiles["p50"])
    p50 = quantiles["p50"]
    p90 = np.maximum(quantiles["p90"], p50)

    calibration = {
        "empirical_le_p10_pct": round(float(100.0 * np.mean(y_test <= p10)), 2),
        "empirical_le_p50_pct": round(float(100.0 * np.mean(y_test <= p50)), 2),
        "empirical_le_p90_pct": round(float(100.0 * np.mean(y_test <= p90)), 2),
        "interval_80pct_coverage": round(float(100.0 * np.mean((y_test >= p10) & (y_test <= p90))), 2),
        "mean_interval_width_min": round(float(np.mean(p90 - p10)), 2),
    }

    sample_messages = [
        {
            "actual_min": round(float(y_test[i]), 1),
            **format_customer_eta_range(p50[i], p90[i]).__dict__,
        }
        for i in range(min(5, len(y_test)))
    ]

    return {
        "train_rows": int(len(train_df)),
        "test_rows": int(len(test_df)),
        "model_comparison": model_comparison,
        "quantile_calibration": calibration,
        "sample_customer_ranges": sample_messages,
        "live_update_example": update_eta_live(
            remaining_km=2.8,
            elapsed_min=11.0,
            traffic_multiplier=1.35,
            stops_remaining=1,
            prep_completed=True,
        ).__dict__,
    }
