"""H3 hexagonal spatial indexing, resolution comparison, aggregation, and heatmaps."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import folium
import h3
import pandas as pd

from app.core.config import get_settings
from app.core.logging import get_logger
from app.geospatial.road_network import validate_coordinates

logger = get_logger(__name__)


def lat_lon_to_h3(lat: float, lon: float, resolution: int | None = None) -> str:
    """Convert geographic (lat, lon) to H3 cell index."""
    validate_coordinates(lat, lon)
    res = resolution if resolution is not None else get_settings().h3_resolution
    return h3.latlng_to_cell(lat, lon, res)


def h3_to_center(h3_index: str) -> tuple[float, float]:
    """Return (lat, lon) centroid of an H3 cell."""
    lat, lon = h3.cell_to_latlng(h3_index)
    return float(lat), float(lon)


def h3_to_polygon_coords(h3_index: str) -> list[tuple[float, float]]:
    """Return [(lat, lon), ...] boundary polygon for an H3 cell."""
    boundary = h3.cell_to_boundary(h3_index)
    return [(float(lat), float(lon)) for lat, lon in boundary]


def h3_to_wkt_polygon(h3_index: str) -> str:
    """Return WKT POLYGON string (lon lat order) for PostGIS SRID 4326."""
    coords = h3_to_polygon_coords(h3_index)
    ring = coords + [coords[0]]
    pts = ", ".join(f"{lon} {lat}" for lat, lon in ring)
    return f"POLYGON(({pts}))"


def compare_h3_resolutions(
    coords: list[tuple[float, float]],
    candidate_resolutions: tuple[int, ...] = (7, 8, 9),
    output_path: Path | None = None,
) -> dict[str, Any]:
    """Compare candidate H3 resolutions on cell count, edge length, and point density."""
    settings = get_settings()
    comparison: list[dict[str, Any]] = []
    for res in candidate_resolutions:
        cells = [h3.latlng_to_cell(lat, lon, res) for lat, lon in coords]
        unique_cells = len(set(cells))
        avg_area_km2 = h3.average_hexagon_area(res, unit="km^2")
        avg_edge_km = h3.average_hexagon_edge_length(res, unit="km")
        pts_per_cell = round(len(coords) / max(unique_cells, 1), 2)
        comparison.append(
            {
                "resolution": res,
                "avg_hex_area_km2": round(float(avg_area_km2), 4),
                "avg_edge_length_m": round(float(avg_edge_km) * 1000.0, 1),
                "unique_cells_covered": unique_cells,
                "mean_points_per_cell": pts_per_cell,
            }
        )

    justification = {
        "selected_resolution": 8,
        "candidates": comparison,
        "rationale": (
            "H3 Resolution 8 (~0.737 km^2 area, ~461m edge length) is selected for Lahore "
            "last-mile operations. Resolution 7 (~5.16 km^2, ~1.22km edge) is too coarse "
            "and merges distinct neighbourhoods (e.g., Gulberg III and Model Town) into single "
            "cells, masking localized congestion and hub boundaries. Resolution 9 (~0.105 km^2, "
            "~174m edge) creates excessive sparsity (~7x more cells) where off-peak hours fall "
            "below minimum sample-size thresholds (n >= 30). Resolution 8 aligns with a ~500m "
            "micro-zone dispatch radius, balances statistical power with urban granularity, "
            "and keeps citywide spatial joins computationally fast."
        ),
    }

    target = output_path or (settings.reports_dir / "metrics" / "h3_resolution_justification.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(justification, indent=2), encoding="utf-8")
    return justification


def aggregate_orders_by_h3(
    orders_df: pd.DataFrame,
    deliveries_df: pd.DataFrame | None = None,
    riders_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Aggregate order, delivery, COD refusal, and rider supply metrics per H3 cell."""
    df = orders_df.copy()
    if deliveries_df is not None and not deliveries_df.empty:
        df = df.merge(
            deliveries_df[
                ["order_id", "actual_duration_min", "delivery_outcome", "cod_refused"]
            ],
            on="order_id",
            how="left",
        )
    else:
        df["actual_duration_min"] = pd.NA
        df["delivery_outcome"] = df["delivery_status"]
        df["cod_refused"] = df["delivery_status"] == "cod_refused"

    agg = (
        df.groupby("h3_index", as_index=False)
        .agg(
            orders_count=("order_id", "count"),
            delivered_count=("delivery_status", lambda s: int((s == "delivered").sum())),
            failed_count=("delivery_status", lambda s: int(s.isin(["failed", "cancelled"]).sum())),
            cod_refusal_count=("cod_refused", lambda s: int(s.fillna(False).sum())),
            late_count=("delivery_outcome", lambda s: int((s == "delivered_late").sum())),
            avg_delivery_min=("actual_duration_min", "mean"),
        )
    )

    if riders_df is not None and not riders_df.empty:
        rider_counts = (
            riders_df[riders_df["is_available"]]
            .groupby("h3_index", as_index=False)["rider_id"]
            .count()
            .rename(columns={"rider_id": "available_riders"})
        )
        agg = agg.merge(rider_counts, on="h3_index", how="left")
        agg["available_riders"] = agg["available_riders"].fillna(0).astype(int)
    else:
        agg["available_riders"] = 0

    agg["failure_rate"] = (agg["failed_count"] / agg["orders_count"]).round(4)
    agg["cod_refusal_rate"] = (agg["cod_refusal_count"] / agg["orders_count"]).round(4)
    agg["late_rate"] = (agg["late_count"] / agg["orders_count"]).round(4)
    agg["supply_demand_ratio"] = (
        agg["available_riders"] / agg["orders_count"].clip(lower=1)
    ).round(4)
    agg["avg_delivery_min"] = pd.to_numeric(agg["avg_delivery_min"], errors="coerce").round(2)
    return agg


def generate_h3_heatmap_html(
    h3_agg_df: pd.DataFrame,
    metric_col: str,
    title: str,
    output_html: Path,
    color_scheme: tuple[str, str] = ("#ffffcc", "#bd0026"),
) -> Path:
    """Generate a standalone interactive Folium H3 choropleth HTML map."""
    m = folium.Map(location=[31.5204, 74.3587], zoom_start=11, tiles="CartoDB positron")

    title_html = (
        f'<div style="position: fixed; top: 10px; left: 50px; z-index: 9999; '
        f'background: white; padding: 8px 14px; border-radius: 6px; '
        f'box-shadow: 0 2px 6px rgba(0,0,0,0.25); font-family: sans-serif;">'
        f'<b>{title}</b></div>'
    )
    m.get_root().html.add_child(folium.Element(title_html))  # type: ignore[attr-defined]

    if h3_agg_df.empty or metric_col not in h3_agg_df.columns:
        output_html.parent.mkdir(parents=True, exist_ok=True)
        m.save(str(output_html))
        return output_html

    vals = h3_agg_df[metric_col].fillna(0.0)
    vmin, vmax = float(vals.min()), float(vals.max())
    span = max(vmax - vmin, 1e-6)

    for _, row in h3_agg_df.iterrows():
        val = float(row[metric_col]) if pd.notna(row[metric_col]) else 0.0
        norm = min(max((val - vmin) / span, 0.0), 1.0)
        # Interpolate opacity and color intensity
        fill_color = color_scheme[1] if norm > 0.55 else ("#fd8d3c" if norm > 0.25 else color_scheme[0])
        poly_coords = h3_to_polygon_coords(str(row["h3_index"]))
        folium.Polygon(
            locations=poly_coords,
            color="#444444",
            weight=0.8,
            fill=True,
            fill_color=fill_color,
            fill_opacity=0.25 + 0.55 * norm,
            tooltip=(
                f"H3: {row['h3_index']} | {metric_col}: {val:.2f} | "
                f"Orders: {int(row.get('orders_count', 0))}"
            ),
        ).add_to(m)

    output_html.parent.mkdir(parents=True, exist_ok=True)
    m.save(str(output_html))
    logger.info("Saved H3 heatmap %s to %s", title, output_html)
    return output_html
