"""Task 5: Restaurant Prep-Time Prediction & Just-in-Time Rider Dispatch Simulation."""

from __future__ import annotations

from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error

PREP_FEATURES = [
    "order_value_pkr",
    "hour",
    "day_of_week",
    "is_weekend",
    "is_lunch_peak",
    "is_dinner_peak",
    "is_ramadan",
    "is_rain",
    "hub_code",
]


def train_and_evaluate_prep_time(df: pd.DataFrame) -> dict[str, Any]:
    """Predict prep time and measure rider waiting time saved via JIT dispatch."""
    ordered = df.sort_values("order_timestamp").reset_index(drop=True)
    ordered["order_value_pkr"] = ordered["order_value_pkr"].astype(float)

    split_idx = int(len(ordered) * 0.80)
    train_df = ordered.iloc[:split_idx]
    test_df = ordered.iloc[split_idx:]

    model = lgb.LGBMRegressor(
        n_estimators=180,
        learning_rate=0.05,
        num_leaves=31,
        random_state=42,
        verbose=-1,
    )
    model.fit(train_df[PREP_FEATURES], train_df["prep_time_min"])
    pred_prep = model.predict(test_df[PREP_FEATURES])
    actual_prep = test_df["prep_time_min"].to_numpy()

    mae_min = round(float(mean_absolute_error(actual_prep, pred_prep)), 3)

    # Simulate rider travel time to merchant/hub (~6.5 min average in Lahore)
    rng = np.random.default_rng(42)
    rider_to_hub_min = np.clip(rng.normal(6.5, 2.0, size=len(test_df)), 2.0, 15.0)

    # Policy A (Naive): Dispatch immediately at t=0 -> rider waits max(0, actual_prep - rider_to_hub)
    naive_wait = np.maximum(0.0, actual_prep - rider_to_hub_min)

    # Policy B (JIT ML Dispatch): Delay dispatch so rider arrives ~1 min before predicted prep completion
    dispatch_delay = np.maximum(0.0, pred_prep - rider_to_hub_min - 1.0)
    jit_arrival = dispatch_delay + rider_to_hub_min
    jit_wait = np.maximum(0.0, actual_prep - jit_arrival)
    food_cold_wait = np.maximum(0.0, jit_arrival - actual_prep)

    mean_naive_wait = round(float(np.mean(naive_wait)), 2)
    mean_jit_wait = round(float(np.mean(jit_wait)), 2)
    saved_per_order = round(mean_naive_wait - mean_jit_wait, 2)
    daily_hours_saved_25k = round((saved_per_order * 25000.0) / 60.0, 1)

    return {
        "prep_mae_min": mae_min,
        "mean_actual_prep_min": round(float(np.mean(actual_prep)), 2),
        "naive_dispatch_wait_min": mean_naive_wait,
        "jit_dispatch_wait_min": mean_jit_wait,
        "wait_saved_per_order_min": saved_per_order,
        "wait_reduction_pct": round(100.0 * saved_per_order / max(mean_naive_wait, 1e-6), 2),
        "projected_daily_hours_saved_at_25k_orders": daily_hours_saved_25k,
        "mean_food_hold_after_ready_min": round(float(np.mean(food_cold_wait)), 2),
    }
