"""Task 3: Citywide 24-Hour H3 Hourly Demand Forecasting (Seasonal Naive vs LightGBM)."""

from __future__ import annotations

from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd


def compute_wape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Weighted Absolute Percentage Error (%)."""
    denom = float(np.sum(np.abs(y_true)))
    if denom <= 0:
        return 0.0
    return round(float(100.0 * np.sum(np.abs(y_true - y_pred)) / denom), 2)


def train_and_evaluate_demand_forecast(
    orders: pd.DataFrame,
    events: pd.DataFrame,
    min_cell_orders: int = 15,
) -> dict[str, Any]:
    """Forecast hourly orders across ALL active Lahore H3 cells for the next 24h."""
    df = orders.copy()
    df["order_timestamp"] = pd.to_datetime(df["order_timestamp"])
    cell_counts = df["h3_index"].value_counts()
    active_cells = cell_counts[cell_counts >= min_cell_orders].index.tolist()
    if not active_cells:
        active_cells = cell_counts.index.tolist()
    df = df[df["h3_index"].isin(active_cells)].copy()

    df["date"] = df["order_timestamp"].dt.date
    df["hour"] = df["order_timestamp"].dt.hour

    hourly = (
        df.groupby(["h3_index", "date", "hour"], as_index=False)["order_id"]
        .count()
        .rename(columns={"order_id": "orders_count"})
    )

    all_dates = sorted(hourly["date"].unique())
    grid = pd.MultiIndex.from_product(
        [active_cells, all_dates, range(24)],
        names=["h3_index", "date", "hour"],
    ).to_frame(index=False)
    panel = grid.merge(hourly, on=["h3_index", "date", "hour"], how="left").fillna({"orders_count": 0})
    panel["dt"] = pd.to_datetime(panel["date"])
    panel["day_of_week"] = panel["dt"].dt.weekday
    panel["is_weekend"] = panel["day_of_week"].isin([5, 6]).astype(int)

    # Event flags + sale intensity (0=none, 1=weekend_promo, 2=flash_sale, 3=mega_sale)
    ev = events.copy()
    ev["date"] = pd.to_datetime(ev["event_date"]).dt.date
    ev_map = ev.set_index("date").to_dict(orient="index")
    panel["is_ramadan"] = panel["date"].map(
        lambda d: "ramadan=True" in str(ev_map.get(d, {}).get("description", ""))
    ).astype(int)
    panel["is_rain"] = panel["date"].map(
        lambda d: "rain=none" not in str(ev_map.get(d, {}).get("description", "rain=none"))
    ).astype(int)
    panel["sale_intensity"] = panel["date"].map(
        lambda d: 3
        if "mega_sale" in str(ev_map.get(d, {}).get("description", ""))
        else (
            2
            if "flash_sale" in str(ev_map.get(d, {}).get("description", ""))
            else (1 if "weekend_promo" in str(ev_map.get(d, {}).get("description", "")) else 0)
        )
    ).astype(int)
    panel["is_sale"] = (panel["sale_intensity"] > 0).astype(int)
    panel["demand_multiplier"] = panel["date"].map(
        lambda d: float(ev_map.get(d, {}).get("demand_multiplier", 1.0))
    )

    panel = panel.sort_values(["h3_index", "dt", "hour"]).reset_index(drop=True)
    panel["lag_24h"] = panel.groupby("h3_index")["orders_count"].shift(24)
    panel["lag_168h"] = panel.groupby("h3_index")["orders_count"].shift(168)
    panel["rolling_7d_same_hour"] = (
        panel.groupby(["h3_index", "hour"])["orders_count"]
        .transform(lambda s: s.shift(1).rolling(7, min_periods=1).mean())
    )
    panel["h3_code"] = panel["h3_index"].astype("category").cat.codes
    panel = panel.dropna(subset=["lag_24h"]).reset_index(drop=True)

    # 21-day temporal holdout so test set contains normal, Ramadan, sale, and rain days
    unique_dates = sorted(panel["date"].unique())
    test_days = min(21, max(1, len(unique_dates) // 3))
    cutoff_date = unique_dates[-test_days]
    train_df = panel[panel["date"] < cutoff_date]
    test_df = panel[panel["date"] >= cutoff_date]

    feat_cols = [
        "h3_code",
        "hour",
        "day_of_week",
        "is_weekend",
        "is_ramadan",
        "is_rain",
        "sale_intensity",
        "demand_multiplier",
        "lag_24h",
        "lag_168h",
        "rolling_7d_same_hour",
    ]

    model = lgb.LGBMRegressor(
        n_estimators=220,
        learning_rate=0.05,
        num_leaves=31,
        random_state=42,
        verbose=-1,
    )
    model.fit(train_df[feat_cols], train_df["orders_count"])

    y_true = test_df["orders_count"].to_numpy()
    naive_pred = test_df["lag_24h"].to_numpy()
    lgb_pred = np.clip(model.predict(test_df[feat_cols]), 0.0, None)

    breakdown = {}
    for label, mask in [
        ("overall", np.ones(len(test_df), dtype=bool)),
        ("normal_days", (test_df["is_ramadan"].to_numpy() == 0) & (test_df["is_sale"].to_numpy() == 0)),
        ("ramadan", test_df["is_ramadan"].to_numpy() == 1),
        ("sale_days", test_df["is_sale"].to_numpy() == 1),
        ("rain_days", test_df["is_rain"].to_numpy() == 1),
    ]:
        if np.any(mask):
            breakdown[label] = {
                "rows": int(np.sum(mask)),
                "seasonal_naive_wape_pct": compute_wape(y_true[mask], naive_pred[mask]),
                "lightgbm_wape_pct": compute_wape(y_true[mask], lgb_pred[mask]),
            }

    return {
        "h3_cells_forecasted": len(active_cells),
        "train_rows": int(len(train_df)),
        "test_rows": int(len(test_df)),
        "wape_comparison": breakdown,
    }
