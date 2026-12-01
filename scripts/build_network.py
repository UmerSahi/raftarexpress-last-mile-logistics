"""Build Lahore road network and run Straight-Line vs Road-Distance analysis (>=500 OD pairs)."""

from __future__ import annotations

import json

import folium
import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from app.core.config import get_settings
from app.core.logging import get_logger
from app.geospatial.osm_extractor import (
    extract_lahore_boundary,
    extract_lahore_landmarks,
    extract_lahore_road_network,
)
from app.geospatial.road_network import load_road_network
from app.geospatial.routing_engine import (
    NetworkXRoutingBackend,
    RoutingEngine,
    compute_straight_vs_road_comparison,
)

logger = get_logger(__name__)


def run_straight_vs_road_analysis(n_pairs: int = 550, seed: int = 42) -> dict:
    """Sample >=500 OD pairs from the Lahore road network and compare Haversine vs Road distance."""
    settings = get_settings()
    graph = load_road_network()
    nodes = list(graph.nodes(data=True))
    rng = np.random.default_rng(seed)

    od_pairs: list[tuple[tuple[float, float], tuple[float, float]]] = []
    idx_a = rng.integers(0, len(nodes), size=n_pairs)
    idx_b = rng.integers(0, len(nodes), size=n_pairs)
    for i, j in zip(idx_a, idx_b, strict=False):
        if i == j:
            continue
        na, nb = nodes[int(i)][1], nodes[int(j)][1]
        od_pairs.append(((float(na["y"]), float(na["x"])), (float(nb["y"]), float(nb["x"]))))

    engine = RoutingEngine(backend=NetworkXRoutingBackend(graph))
    result = compute_straight_vs_road_comparison(engine, od_pairs)
    df = pd.DataFrame(result["rows"])

    csv_path = settings.reports_dir / "metrics" / "straight_vs_road_od.csv"
    df.to_csv(csv_path, index=False)

    summary = {
        "total_evaluated_pairs": int(len(df)),
        "unavailable_pairs": int(result["unavailable_count"]),
        "backend_used": df["backend"].iloc[0] if not df.empty else "none",
        "mean_straight_km": round(float(df["straight_km"].mean()), 3),
        "mean_road_km": round(float(df["road_km"].mean()), 3),
        "mean_detour_ratio": round(float(df["detour_ratio"].mean()), 3),
        "median_detour_ratio": round(float(df["detour_ratio"].median()), 3),
        "p90_detour_ratio": round(float(df["detour_ratio"].quantile(0.90)), 3),
        "max_detour_ratio": round(float(df["detour_ratio"].max()), 3),
        "mean_duration_min": round(float(df["duration_min"].mean()), 2),
        "high_detour_pairs_gt_1_6": int((df["detour_ratio"] > 1.6).sum()),
    }
    summary_path = settings.reports_dir / "metrics" / "straight_vs_road_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    # 1. Histogram of Detour Ratio
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.hist(df["detour_ratio"].clip(upper=3.0), bins=35, color="#1f77b4", edgecolor="white")
    ax.axvline(summary["mean_detour_ratio"], color="red", linestyle="--", label=f"Mean: {summary['mean_detour_ratio']:.2f}")
    ax.axvline(summary["median_detour_ratio"], color="orange", linestyle=":", label=f"Median: {summary['median_detour_ratio']:.2f}")
    ax.set_title(f"Lahore Road-to-Straight-Line Detour Ratio Distribution (n={len(df)})")
    ax.set_xlabel("Road Distance / Straight-Line Distance Ratio")
    ax.set_ylabel("Number of OD Pairs")
    ax.legend()
    fig.tight_layout()
    fig.savefig(settings.reports_dir / "figures" / "detour_ratio_histogram.png", dpi=150)
    plt.close(fig)

    # 2. Scatter Plot: Straight-Line vs Road Distance
    fig, ax = plt.subplots(figsize=(8, 6))
    sc = ax.scatter(
        df["straight_km"],
        df["road_km"],
        c=df["detour_ratio"].clip(upper=2.5),
        cmap="viridis",
        alpha=0.65,
        s=18,
    )
    max_val = max(df["straight_km"].max(), df["road_km"].max())
    ax.plot([0, max_val], [0, max_val], "r--", linewidth=1, label="1:1 Straight Line")
    plt.colorbar(sc, ax=ax, label="Detour Ratio")
    ax.set_title("Straight-Line (Haversine) vs Actual Lahore Road Distance")
    ax.set_xlabel("Straight-Line Distance (km)")
    ax.set_ylabel("Road Network Distance (km)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(settings.reports_dir / "figures" / "straight_vs_road_scatter.png", dpi=150)
    plt.close(fig)

    # 3. Geographic Folium Visualization of High-Detour Corridors
    m = folium.Map(location=[31.5204, 74.3587], zoom_start=11, tiles="CartoDB positron")
    high_detour = df.sort_values("detour_ratio", ascending=False).head(50)
    for _, row in high_detour.iterrows():
        folium.PolyLine(
            locations=[(row["orig_lat"], row["orig_lon"]), (row["dest_lat"], row["dest_lon"])],
            color="#d62728",
            weight=2.5,
            opacity=0.65,
            tooltip=f"Detour Ratio: {row['detour_ratio']:.2f} | Straight: {row['straight_km']} km | Road: {row['road_km']} km",
        ).add_to(m)
    m.save(str(settings.reports_dir / "maps" / "high_detour_od_map.html"))

    # 4. Written Engineering Interpretation
    interpretation = f"""# Straight-Line vs Road Distance Engineering Analysis (Lahore)

## Summary Metrics (n = {summary['total_evaluated_pairs']} OD Pairs)
- **Mean Straight-Line Distance**: {summary['mean_straight_km']} km
- **Mean Road Network Distance**: {summary['mean_road_km']} km
- **Mean Detour Ratio (Road / Straight-Line)**: {summary['mean_detour_ratio']}
- **Median Detour Ratio**: {summary['median_detour_ratio']}
- **90th Percentile Detour Ratio**: {summary['p90_detour_ratio']}
- **High-Detour Pairs (Ratio > 1.60)**: {summary['high_detour_pairs_gt_1_6']}

## Why Straight-Line Distance Fails in Lahore Last-Mile Operations
1. **Barrier & Canal Crossings**: Lahore is bisected by the Bambawali-Ravi-Bedian (BRB) Canal, Lahore Canal, railway corridors, and Ring Road interchanges. Two points 800m apart across the canal often require 2.5–4.0 km of road travel to reach a bridge/underpass.
2. **One-Way & Divided Arterials**: Major corridors (Mall Road, Ferozepur Road, Jail Road, Canal Bank Road) enforce U-turn loops that inflate short-hop distances by 1.5x–2.5x.
3. **ETA & Dispatch Impact**: Dispatching riders using Haversine radius underestimates travel distance by ~{round((float(summary['mean_detour_ratio']) - 1.0) * 100, 1)}% on average and by >60% on high-detour pairs, directly causing inaccurate ETAs and late deliveries.
"""
    (settings.reports_dir / "metrics" / "straight_vs_road_interpretation.md").write_text(
        interpretation, encoding="utf-8"
    )
    logger.info("Completed straight-vs-road analysis: %s", summary)
    return summary


def main() -> None:
    settings = get_settings()
    graphml_path = settings.processed_dir / "lahore_drive.graphml"
    landmarks_path = settings.reference_dir / "lahore_landmarks.csv"

    if not (settings.raw_dir / "lahore_boundary.gpkg").exists():
        extract_lahore_boundary()
    if not graphml_path.exists():
        extract_lahore_road_network()
    if not landmarks_path.exists():
        extract_lahore_landmarks()

    run_straight_vs_road_analysis(n_pairs=550, seed=settings.random_seed)


if __name__ == "__main__":
    main()
