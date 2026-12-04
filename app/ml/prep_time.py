"""Task 5: Observed Prep-Time Prediction & Realistic Just-in-Time Dispatch Savings."""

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
    """Predict observed prep-to-pickup time and measure realistic savings vs fixed-buffer dispatch."""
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
    model.fit(train_df[PREP_FEATURES], train_df["observed_prep_min"])
    pred_prep = model.predict(test_df[PREP_FEATURES])
    actual_prep = test_df["observed_prep_min"].to_numpy()

    mae_min = round(float(mean_absolute_error(actual_prep, pred_prep)), 3)

    # Realistic rider travel time to merchant/hub (~4.5 min average in dense Lahore zones)
    rng = np.random.default_rng(42)
    rider_to_hub_min = np.clip(rng.normal(4.5, 1.5, size=len(test_df)), 1.5, 10.0)

    # Realistic Baseline: Fixed 2-min dispatch hold
    baseline_arrival = 2.0 + rider_to_hub_min
    baseline_wait = np.maximum(0.0, actual_prep - baseline_arrival)

    # ML JIT Policy: Delay dispatch so rider arrives ~0.5 min before predicted prep completion
    jit_delay = np.maximum(0.0, pred_prep - rider_to_hub_min - 0.5)
    jit_arrival = jit_delay + rider_to_hub_min
    jit_wait = np.maximum(0.0, actual_prep - jit_arrival)
    food_cold_wait = np.maximum(0.0, jit_arrival - actual_prep)

    mean_base_wait = round(float(np.mean(baseline_wait)), 2)
    mean_jit_wait = round(float(np.mean(jit_wait)), 2)
    saved_per_order = round(max(0.0, mean_base_wait - mean_jit_wait), 2)
    daily_hours_saved_25k = round((saved_per_order * 25000.0) / 60.0, 1)

    return {
        "prep_mae_min": mae_min,
        "mean_actual_prep_min": round(float(np.mean(actual_prep)), 2),
        "baseline_fixed_buffer_wait_min": mean_base_wait,
        "jit_dispatch_wait_min": mean_jit_wait,
        "wait_saved_per_order_min": saved_per_order,
        "wait_reduction_pct": round(100.0 * saved_per_order / max(mean_base_wait, 1e-6), 2),
        "projected_daily_hours_saved_at_25k_orders": daily_hours_saved_25k,
        "mean_food_hold_after_ready_min": round(float(np.mean(food_cold_wait)), 2),
    }
