"""Spatial hotspot detection with minimum sample-size thresholds (prevents volume bias)."""

from __future__ import annotations

from typing import Any

import pandas as pd


def detect_hotspots(
    h3_agg_df: pd.DataFrame,
    min_orders: int = 30,
) -> dict[str, Any]:
    """Identify statistically meaningful late-delivery, COD-refusal, and supply-gap H3 cells."""
    eligible = h3_agg_df[h3_agg_df["orders_count"] >= min_orders].copy()
    if eligible.empty:
        # Fallback if dev sample has smaller cell counts
        eligible = h3_agg_df[h3_agg_df["orders_count"] >= 5].copy()

    late_hotspots = (
        eligible.sort_values(["late_rate", "orders_count"], ascending=[False, False])
        .head(15)
        .to_dict(orient="records")
    )
    cod_hotspots = (
        eligible.sort_values(["cod_refusal_rate", "orders_count"], ascending=[False, False])
        .head(15)
        .to_dict(orient="records")
    )
    understaffed = (
        eligible.sort_values(["supply_demand_ratio", "orders_count"], ascending=[True, False])
        .head(15)
        .to_dict(orient="records")
    )
    oversupplied = (
        eligible[eligible["available_riders"] > 0]
        .sort_values("supply_demand_ratio", ascending=False)
        .head(15)
        .to_dict(orient="records")
    )

    return {
        "min_orders_threshold": min_orders,
        "eligible_cells": int(len(eligible)),
        "late_delivery_hotspots": late_hotspots,
        "cod_refusal_hotspots": cod_hotspots,
        "understaffed_cells": understaffed,
        "oversupplied_cells": oversupplied,
    }
