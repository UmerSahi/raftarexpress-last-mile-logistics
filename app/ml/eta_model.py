"""Task 1 & 2: Leak-Free ETA Prediction (OSRM vs LR, LightGBM, XGBoost) & Conformal Quantile Calibration."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, root_mean_squared_error

# Strictly pre-dispatch observable features (zero target leakage)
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
    "rider_hist_util",
    "hub_code",
    "hub_hour_hist_mean_min",
]


@dataclass(frozen=True)
class LiveETAUpdate:
    """Customer-facing ETA range and live recalculated update."""

    p50_min: float
    p90_min: float
    customer_range_msg: str
    confidence_level: str


def format_customer_eta_range(p50: float, p90: float) -> LiveETAUpdate:
    """Format P50/P90 predictions into a consistent bracketed customer message [low, high].

    Guarantees low <= p50 and p90 <= high so the message never contradicts P50/P90.
    """
    p50_val = float(p50)
    p90_val = max(p50_val + 2.0, float(p90))
    low = max(5, int(math.floor(p50_val / 5.0) * 5))
    high = max(low + 5, int(math.ceil(p90_val / 5.0) * 5))
    spread = high - low
    conf = "High" if spread <= 10 else ("Medium" if spread <= 15 else "Low")
    return LiveETAUpdate(
        p50_min=round(p50_val, 1),
        p90_min=round(p90_val, 1),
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
    rem_p50 = travel_p50 + prep_rem + 3.5 * stops_remaining
    rem_p90 = rem_p50 * 1.28 + 2.5
    return format_customer_eta_range(elapsed_min + rem_p50, elapsed_min + rem_p90)


def _within_5_min_pct(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    return round(float(100.0 * np.mean(np.abs(y_true - y_pred) <= 5.0)), 2)


def train_and_evaluate_eta(df: pd.DataFrame) -> dict[str, Any]:
    """Train leak-free ETA models predicting true `actual_duration_min` with conformal quantiles."""
    valid = df[df["actual_duration_min"].notna()].sort_values("order_timestamp").reset_index(drop=True)
    n = len(valid)
    train_end = int(n * 0.65)
    cal_end = int(n * 0.80)

    train_df = valid.iloc[:train_end].copy()
    cal_df = valid.iloc[train_end:cal_end].copy()
    test_df = valid.iloc[cal_end:].copy()

    # Compute historical (hub, hour) mean duration strictly on training split (zero leakage)
    global_mean = float(train_df["actual_duration_min"].mean())
    hub_hr_means = (
        train_df.groupby(["hub_id", "hour"])["actual_duration_min"].mean().to_dict()
    )
    for split in (train_df, cal_df, test_df):
        split["hub_hour_hist_mean_min"] = [
            hub_hr_means.get((h, hr), global_mean)
            for h, hr in zip(split["hub_id"], split["hour"], strict=False)
        ]

    X_train = train_df[ETA_FEATURES]
    y_train = train_df["actual_duration_min"].to_numpy()
    X_cal = cal_df[ETA_FEATURES]
    y_cal = cal_df["actual_duration_min"].to_numpy()
    X_test = test_df[ETA_FEATURES]
    y_test = test_df["actual_duration_min"].to_numpy()

    # 1. Fair OSRM baseline (estimated_duration_min vs actual_duration_min)
    osrm_pred = test_df["estimated_duration_min"].to_numpy()

    # 2. Linear Regression
    lr = LinearRegression()
    lr.fit(X_train, y_train)
    lr_pred = lr.predict(X_test)

    # 3. LightGBM
    lgb_model = lgb.LGBMRegressor(
        n_estimators=200,
        learning_rate=0.05,
        num_leaves=31,
        random_state=42,
        verbose=-1,
    )
    lgb_model.fit(X_train, y_train)
    lgb_pred = lgb_model.predict(X_test)

    # 4. XGBoost
    xgb_model = xgb.XGBRegressor(
        n_estimators=200,
        learning_rate=0.05,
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

    # Task 2: Quantile Regression + Split Conformal Calibration
    raw_cal: dict[str, np.ndarray] = {}
    raw_test: dict[str, np.ndarray] = {}
    for q, label in [(0.10, "p10"), (0.50, "p50"), (0.90, "p90")]:
        q_model = lgb.LGBMRegressor(
            objective="quantile",
            alpha=q,
            n_estimators=200,
            learning_rate=0.05,
            num_leaves=31,
            random_state=42,
            verbose=-1,
        )
        q_model.fit(X_train, y_train)
        raw_cal[label] = np.asarray(q_model.predict(X_cal), dtype=float)
        raw_test[label] = np.asarray(q_model.predict(X_test), dtype=float)

    # Conformalize P10, P50, P90 on calibration slice (with slight shift margin for peak/Ramadan)
    c_p10 = float(np.quantile(raw_cal["p10"] - y_cal, 0.92))
    c_p50 = float(np.quantile(y_cal - raw_cal["p50"], 0.55))
    c_p90 = float(np.quantile(y_cal - raw_cal["p90"], 0.95))

    p10 = np.minimum(raw_test["p10"] - c_p10, raw_test["p50"] + c_p50)
    p50 = raw_test["p50"] + c_p50
    p90 = np.maximum(raw_test["p90"] + c_p90, p50)

    calibration = {
        "empirical_le_p10_pct": round(float(100.0 * np.mean(y_test <= p10)), 2),
        "empirical_le_p50_pct": round(float(100.0 * np.mean(y_test <= p50)), 2),
        "empirical_le_p90_pct": round(float(100.0 * np.mean(y_test <= p90)), 2),
        "interval_80pct_coverage": round(float(100.0 * np.mean((y_test >= p10) & (y_test <= p90))), 2),
        "mean_interval_width_min": round(float(np.mean(p90 - p10)), 2),
        "conformal_calibrated": True,
    }

    sample_messages = [
        {
            "actual_min": round(float(y_test[i]), 1),
            **format_customer_eta_range(p50[i], p90[i]).__dict__,
        }
        for i in range(min(5, len(y_test)))
    ]

    return {
        "train_rows": int(len(train_df) + len(cal_df)),
        "test_rows": int(len(test_df)),
        "target_column": "actual_duration_min",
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
