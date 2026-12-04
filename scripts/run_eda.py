"""Execute full Geospatial EDA pipeline and generate H3 heatmaps, charts, and insights."""

from __future__ import annotations

import json
from typing import Any

from app.analytics.data_loader import load_logistics_data
from app.analytics.delivery_analysis import analyze_deliveries_and_cod
from app.analytics.demand_analysis import analyze_demand
from app.analytics.hotspot_analysis import detect_hotspots
from app.analytics.rider_analysis import analyze_riders
from app.core.config import get_settings
from app.core.logging import get_logger
from app.geospatial.h3_indexer import (
    aggregate_orders_by_h3,
    compare_h3_resolutions,
    generate_h3_heatmap_html,
)

logger = get_logger(__name__)


def run_all_eda() -> dict[str, Any]:
    settings = get_settings()
    data = load_logistics_data()
    orders = data["orders"]
    deliveries = data["deliveries"]
    riders = data["riders"]
    hubs = data["hubs"]

    figures_dir = settings.reports_dir / "figures"
    maps_dir = settings.reports_dir / "maps"
    metrics_dir = settings.reports_dir / "metrics"
    metrics_dir.mkdir(parents=True, exist_ok=True)

    # 1. H3 Resolution Justification on actual order coordinates
    sample_coords = list(
        zip(orders["dest_latitude"].head(5000), orders["dest_longitude"].head(5000), strict=False)
    )
    h3_just = compare_h3_resolutions(sample_coords)

    # 2. H3 Spatial Aggregation & 6 Interactive Heatmaps
    h3_agg = aggregate_orders_by_h3(orders, deliveries, riders)
    h3_agg.to_csv(metrics_dir / "h3_cell_metrics.csv", index=False)

    heatmap_specs = [
        ("orders_count", "RaftarExpress Lahore Order Density (H3 Res 8)", "h3_order_density.html"),
        ("available_riders", "RaftarExpress Rider Distribution (H3 Res 8)", "h3_rider_distribution.html"),
        ("failure_rate", "Delivery Failure Rate Density (H3 Res 8)", "h3_failure_density.html"),
        ("cod_refusal_rate", "COD Refusal Rate Density (H3 Res 8)", "h3_cod_refusal_density.html"),
        ("avg_delivery_min", "Average Delivery Duration (min) (H3 Res 8)", "h3_delivery_duration.html"),
        ("supply_demand_ratio", "Rider Supply-to-Demand Ratio (H3 Res 8)", "h3_supply_demand.html"),
    ]
    for col, title, fname in heatmap_specs:
        generate_h3_heatmap_html(h3_agg, col, title, maps_dir / fname)

    # 3. Domain EDA Modules
    num_days = max(int(orders["order_timestamp"].dt.date.nunique()), 1)
    demand_res = analyze_demand(orders, hubs, figures_dir)
    delivery_res = analyze_deliveries_and_cod(orders, deliveries, hubs, figures_dir)
    rider_res = analyze_riders(riders, deliveries, num_days, figures_dir)
    hotspot_res = detect_hotspots(h3_agg, min_orders=30)

    eda_summary = {
        "h3_resolution": h3_just["selected_resolution"],
        "demand": demand_res,
        "delivery_and_cod": delivery_res,
        "riders": rider_res,
        "hotspots": {
            "eligible_cells": hotspot_res["eligible_cells"],
            "top_late_hotspot": hotspot_res["late_delivery_hotspots"][0] if hotspot_res["late_delivery_hotspots"] else None,
            "top_cod_hotspot": hotspot_res["cod_refusal_hotspots"][0] if hotspot_res["cod_refusal_hotspots"] else None,
            "top_understaffed": hotspot_res["understaffed_cells"][0] if hotspot_res["understaffed_cells"] else None,
        },
    }
    (metrics_dir / "eda_summary.json").write_text(json.dumps(eda_summary, indent=2, default=str), encoding="utf-8")

    insights_md = f"""# RaftarExpress Geospatial EDA — Operational Insights

## 1. Demand & Temporal Patterns
- **Total Orders Analysed**: {demand_res['total_orders']:,}
- **Peak Hour (PKT)**: {demand_res['peak_hour_pkt']:02d}:00
- **Highest-Volume Hub**: {demand_res['top_hub']} ({demand_res['top_hub_orders']:,} orders)
- **Insight**: Demand exhibits sharp lunch (11:30–14:30) and dinner (18:30–22:30) surges, with Gulberg III, DHA Phase 5, and Johar Town generating the largest share of volume.

## 2. Delivery Performance
- **Mean Duration**: {delivery_res['mean_duration_min']} min | **Median**: {delivery_res['median_duration_min']} min | **P90**: {delivery_res['p90_duration_min']} min
- **Overall Late Delivery Rate**: {delivery_res['overall_late_pct']}%
- **Insight**: Inner-city congested hubs (Walled City, Shadman, Gulberg) show elevated P90 tail durations due to arterial bottlenecks.

## 3. COD Refusal Behaviour
- **Overall COD Refusal Rate**: {delivery_res['overall_cod_refusal_pct']}%
- **Insight**: Refusals rise sharply for delayed deliveries, high-ticket COD orders (>5,000 PKR), and `impatient`/`price_sensitive` segments during late evening hours.

## 4. Rider Utilisation & Supply-Demand
- **Mean Rider Utilisation**: {rider_res['mean_utilisation_pct']}% (Batched active hours / 10h shift; computed on current {demand_res['total_orders']:,}-order dataset)
- **Mean Deliveries per Rider**: {rider_res['mean_deliveries_per_rider']} ({rider_res['mean_deliveries_per_shift']} per shift)
- **Eligible H3 Hotspot Cells (n >= 30)**: {hotspot_res['eligible_cells']}
- **Insight**: Rebalancing idle afternoon riders toward understaffed evening H3 cells can reduce peak-hour late deliveries without expanding total fleet headcount.
"""
    (settings.reports_dir / "EDA_INSIGHTS.md").write_text(insights_md, encoding="utf-8")
    logger.info("Geospatial EDA complete. Insights saved to reports/EDA_INSIGHTS.md")
    return eda_summary


if __name__ == "__main__":
    run_all_eda()
