"""Task 3: 24-Hour H3 Hourly Demand Forecasting (Seasonal Naive vs LightGBM)."""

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
    top_n_cells: int = 80,
) -> dict[str, Any]:
    """Forecast hourly orders per H3 hexagon for the next 24h using LightGBM vs Seasonal Naive."""
    df = orders.copy()
    df["order_timestamp"] = pd.to_datetime(df["order_timestamp"])
    top_cells = df["h3_index"].value_counts().head(top_n_cells).index.tolist()
    df = df[df["h3_index"].isin(top_cells)].copy()

    df["date"] = df["order_timestamp"].dt.date
    df["hour"] = df["order_timestamp"].dt.hour

    hourly = (
        df.groupby(["h3_index", "date", "hour"], as_index=False)["order_id"]
        .count()
        .rename(columns={"order_id": "orders_count"})
    )

    # Complete grid of (h3_index, date, hour) so zero-order hours are preserved
    all_dates = sorted(hourly["date"].unique())
    grid = pd.MultiIndex.from_product(
        [top_cells, all_dates, range(24)],
        names=["h3_index", "date", "hour"],
    ).to_frame(index=False)
    panel = grid.merge(hourly, on=["h3_index", "date", "hour"], how="left").fillna({"orders_count": 0})
    panel["dt"] = pd.to_datetime(panel["date"])
    panel["day_of_week"] = panel["dt"].dt.weekday
    panel["is_weekend"] = panel["day_of_week"].isin([5, 6]).astype(int)

    # Event flags
    ev = events.copy()
    ev["date"] = pd.to_datetime(ev["event_date"]).dt.date
    ev_map = ev.set_index("date").to_dict(orient="index")
    panel["is_ramadan"] = panel["date"].map(lambda d: "ramadan=True" in str(ev_map.get(d, {}).get("description", ""))).astype(int)
    panel["is_rain"] = panel["date"].map(lambda d: "rain=none" not in str(ev_map.get(d, {}).get("description", "rain=none"))).astype(int)
    panel["is_sale"] = panel["date"].map(lambda d: "sale=none" not in str(ev_map.get(d, {}).get("description", "sale=none"))).astype(int)

    panel = panel.sort_values(["h3_index", "dt", "hour"]).reset_index(drop=True)
    panel["lag_24h"] = panel.groupby("h3_index")["orders_count"].shift(24)
    panel["lag_168h"] = panel.groupby("h3_index")["orders_count"].shift(168)
    panel["rolling_7d_same_hour"] = (
        panel.groupby(["h3_index", "hour"])["orders_count"]
        .transform(lambda s: s.shift(1).rolling(7, min_periods=1).mean())
    )
    panel["h3_code"] = panel["h3_index"].astype("category").cat.codes
    panel = panel.dropna(subset=["lag_24h"]).reset_index(drop=True)

    # Temporal split: up to last 14 days as test horizon (covers normal, rain, sale, and Ramadan days)
    unique_dates = sorted(panel["date"].unique())
    test_days = min(14, max(1, len(unique_dates) // 3))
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
        "is_sale",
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
        "h3_cells_forecasted": top_n_cells,
        "train_rows": int(len(train_df)),
        "test_rows": int(len(test_df)),
        "wape_comparison": breakdown,
    }
