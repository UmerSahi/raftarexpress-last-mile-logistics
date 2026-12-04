"""OpenStreetMap extraction for Lahore road network, boundary, and landmarks.

Supports two extraction modes:
1. Local Geofabrik PBF (`data/raw/pakistan-latest.osm.pbf`) via GDAL/pyogrio (zero Overpass timeouts).
2. Overpass API via OSMnx (`graph_from_bbox` / `features_from_bbox`) when no local PBF is present.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

import geopandas as gpd
import networkx as nx
import osmnx as ox
import pandas as pd
import pyogrio
from shapely.geometry import LineString

from app.core.config import get_settings
from app.core.exceptions import GeospatialError
from app.core.logging import get_logger

logger = get_logger(__name__)

# Urban Lahore bounding box covering DHA, Gulberg, Model Town, Johar Town,
# Bahria Town, Cantt, Iqbal Town, Walled City, Township, and Shahdara.
LAHORE_BBOX = (74.18, 31.38, 74.48, 31.63)  # (west, south, east, north)

DEFAULT_HIGHWAY_SPEEDS_KPH: dict[str, float] = {
    "motorway": 80.0,
    "motorway_link": 50.0,
    "trunk": 60.0,
    "trunk_link": 40.0,
    "primary": 45.0,
    "primary_link": 35.0,
    "secondary": 35.0,
    "secondary_link": 28.0,
    "tertiary": 28.0,
    "tertiary_link": 22.0,
    "residential": 20.0,
    "living_street": 15.0,
    "unclassified": 20.0,
    "service": 15.0,
}

DRIVABLE_HIGHWAYS = set(DEFAULT_HIGHWAY_SPEEDS_KPH.keys())


def _extract_highway_type(raw_hw: Any) -> str:
    if isinstance(raw_hw, list) and raw_hw:
        return str(raw_hw[0])
    if raw_hw is None:
        return "unclassified"
    return str(raw_hw)


def _parse_other_tags(raw: Any) -> dict[str, str]:
    """Parse GDAL OSM hstore `other_tags` string into a dictionary."""
    if not isinstance(raw, str) or not raw:
        return {}
    return dict(re.findall(r'"([^"]+)"=>"([^"]*)"', raw))


def extract_lahore_boundary(output_path: Path | None = None) -> gpd.GeoDataFrame:
    """Retrieve the Lahore administrative boundary from OpenStreetMap."""
    settings = get_settings()
    target = output_path or (settings.raw_dir / "lahore_boundary.gpkg")
    ox.settings.use_cache = True
    ox.settings.cache_folder = str(settings.cache_dir / "osmnx")
    ox.settings.requests_timeout = 60

    try:
        gdf = ox.geocode_to_gdf("Lahore, Punjab, Pakistan")
        gdf = gdf.to_crs(settings.lahore_crs_geo)
        gdf.to_file(target, driver="GPKG")
        logger.info("Saved Lahore administrative boundary to %s", target)
        return gdf
    except Exception as exc:
        raise GeospatialError(f"Failed to retrieve Lahore boundary: {exc}") from exc


def _build_graph_from_local_pbf(
    pbf_path: Path,
    bbox: tuple[float, float, float, float],
) -> nx.MultiDiGraph:
    """Read drivable Lahore roads from a local .osm.pbf file via pyogrio and build a MultiDiGraph."""
    logger.info("Reading Lahore drivable roads from local PBF %s (bbox=%s)", pbf_path, bbox)
    gdf = pyogrio.read_dataframe(
        pbf_path,
        layer="lines",
        bbox=bbox,
        where="highway IS NOT NULL",
        columns=["osm_id", "name", "highway", "other_tags"],
    )
    gdf = gdf[gdf["highway"].isin(DRIVABLE_HIGHWAYS)].copy()
    if gdf.empty:
        raise GeospatialError("No drivable roads found in PBF for Lahore bbox.")

    # Count vertex occurrences to split ways at true road intersections
    coord_counts: Counter[tuple[float, float]] = Counter()
    valid_rows: list[tuple[Any, LineString]] = []
    for _, row in gdf.iterrows():
        geom = row.geometry
        if isinstance(geom, LineString) and len(geom.coords) >= 2:
            rounded = [(round(float(x), 6), round(float(y), 6)) for x, y in geom.coords]
            coord_counts[rounded[0]] += 2  # endpoints are always nodes
            coord_counts[rounded[-1]] += 2
            for pt in rounded[1:-1]:
                coord_counts[pt] += 1
            valid_rows.append((row, geom))

    node_id_map: dict[tuple[float, float], int] = {}

    def _get_node_id(pt: tuple[float, float]) -> int:
        if pt not in node_id_map:
            nid = len(node_id_map) + 1
            node_id_map[pt] = nid
            graph.add_node(nid, x=pt[0], y=pt[1])
        return node_id_map[pt]

    graph = nx.MultiDiGraph(crs="EPSG:4326")
    for row, geom in valid_rows:
        hw = str(row["highway"])
        tags = _parse_other_tags(row.get("other_tags"))
        is_oneway = tags.get("oneway") in ("yes", "1", "true") or hw in ("motorway", "motorway_link")
        maxspeed_raw = tags.get("maxspeed")
        name = row.get("name") if isinstance(row.get("name"), str) else None
        osmid = int(row["osm_id"]) if pd.notna(row.get("osm_id")) else 0

        pts = [(round(float(x), 6), round(float(y), 6)) for x, y in geom.coords]
        seg_start = 0
        for idx in range(1, len(pts)):
            if idx == len(pts) - 1 or coord_counts[pts[idx]] > 1:
                seg_pts = pts[seg_start : idx + 1]
                u = _get_node_id(seg_pts[0])
                v = _get_node_id(seg_pts[-1])
                if u != v:
                    seg_geom = LineString(seg_pts)
                    edge_attrs: dict[str, Any] = {
                        "osmid": osmid,
                        "highway": hw,
                        "oneway": is_oneway,
                        "geometry": seg_geom,
                    }
                    if name:
                        edge_attrs["name"] = name
                    if maxspeed_raw and maxspeed_raw.isdigit():
                        edge_attrs["maxspeed"] = maxspeed_raw
                    graph.add_edge(u, v, **edge_attrs)
                    if not is_oneway:
                        rev_attrs = dict(edge_attrs)
                        rev_attrs["geometry"] = LineString(list(reversed(seg_pts)))
                        graph.add_edge(v, u, **rev_attrs)
                seg_start = idx

    logger.info(
        "Constructed raw Lahore graph from PBF: %d nodes, %d edges",
        graph.number_of_nodes(),
        graph.number_of_edges(),
    )
    return graph


def extract_lahore_road_network(
    bbox: tuple[float, float, float, float] = LAHORE_BBOX,
    graphml_path: Path | None = None,
    gpkg_path: Path | None = None,
    report_path: Path | None = None,
) -> tuple[nx.MultiDiGraph, dict[str, Any]]:
    """Extract, project, enrich, and clean the Lahore drivable road network."""
    settings = get_settings()
    graphml_out = graphml_path or (settings.processed_dir / "lahore_drive.graphml")
    gpkg_out = gpkg_path or (settings.processed_dir / "lahore_drive.gpkg")
    report_out = report_path or (settings.reports_dir / "metrics" / "network_cleaning_report.json")

    local_pbf = settings.raw_dir / "pakistan-latest.osm.pbf"
    if local_pbf.exists():
        source_mode = f"local_pbf:{local_pbf.name}"
        graph = _build_graph_from_local_pbf(local_pbf, bbox)
    else:
        source_mode = "overpass_api"
        ox.settings.use_cache = True
        ox.settings.cache_folder = str(settings.cache_dir / "osmnx")
        ox.settings.requests_timeout = 120
        graph = ox.graph_from_bbox(bbox=bbox, network_type="drive", simplify=True)

    raw_nodes = graph.number_of_nodes()
    raw_edges = graph.number_of_edges()

    # Documented cleaning: retain largest strongly connected component
    sccs = list(nx.strongly_connected_components(graph))
    largest_scc = max(sccs, key=len)
    removed_nodes = raw_nodes - len(largest_scc)
    graph_clean = graph.subgraph(largest_scc).copy()
    clean_nodes = graph_clean.number_of_nodes()
    clean_edges = graph_clean.number_of_edges()

    # Project to UTM Zone 43N (EPSG:32643) to compute accurate metric edge lengths
    graph_proj = ox.project_graph(graph_clean, to_crs=settings.lahore_crs_metric)
    for u, v, k, data in graph_proj.edges(keys=True, data=True):
        geom = data.get("geometry")
        length_m = float(geom.length) if geom is not None else float(data.get("length", 0.0))
        hw = _extract_highway_type(data.get("highway"))
        speed_kph = DEFAULT_HIGHWAY_SPEEDS_KPH.get(hw, 20.0)
        maxspeed = data.get("maxspeed")
        if isinstance(maxspeed, list) and maxspeed:
            maxspeed = maxspeed[0]
        if isinstance(maxspeed, (int, float)):
            speed_kph = float(maxspeed)
        elif isinstance(maxspeed, str) and maxspeed.isdigit():
            speed_kph = float(maxspeed)
        travel_time_s = length_m / (speed_kph / 3.6) if speed_kph > 0 else length_m / 5.56

        graph_clean[u][v][k]["length"] = round(length_m, 2)
        graph_clean[u][v][k]["speed_kph"] = round(speed_kph, 1)
        graph_clean[u][v][k]["travel_time"] = round(travel_time_s, 2)
        graph_clean[u][v][k]["highway_clean"] = hw

    ox.save_graphml(graph_clean, filepath=graphml_out)
    ox.save_graph_geopackage(graph_clean, filepath=gpkg_out)

    cleaning_report: dict[str, Any] = {
        "source": source_mode,
        "bbox_w_s_e_n": list(bbox),
        "projected_crs": settings.lahore_crs_metric,
        "storage_crs": settings.lahore_crs_geo,
        "raw_nodes": raw_nodes,
        "raw_edges": raw_edges,
        "strongly_connected_components_found": len(sccs),
        "removed_disconnected_nodes": removed_nodes,
        "removed_disconnected_edges": raw_edges - clean_edges,
        "retained_nodes": clean_nodes,
        "retained_edges": clean_edges,
        "cleaning_rationale": (
            "Retained the largest strongly connected component (SCC) so all "
            "origin-destination pairs in the drivable network are mutually reachable. "
            "Isolated/one-way dead-end fragments were documented rather than silently dropped."
        ),
        "graphml_path": graphml_out.relative_to(settings.base_dir).as_posix() if graphml_out.is_relative_to(settings.base_dir) else graphml_out.name,
        "gpkg_path": gpkg_out.relative_to(settings.base_dir).as_posix() if gpkg_out.is_relative_to(settings.base_dir) else gpkg_out.name,
    }
    report_out.parent.mkdir(parents=True, exist_ok=True)
    report_out.write_text(json.dumps(cleaning_report, indent=2), encoding="utf-8")
    logger.info(
        "Saved cleaned Lahore network (%d nodes, %d edges; removed %d disconnected nodes)",
        clean_nodes,
        clean_edges,
        removed_nodes,
    )
    return graph_clean, cleaning_report


def extract_lahore_landmarks(
    bbox: tuple[float, float, float, float] = LAHORE_BBOX,
    output_csv: Path | None = None,
) -> pd.DataFrame:
    """Extract Lahore landmarks from local PBF (preferred) or OpenStreetMap Overpass."""
    settings = get_settings()
    csv_out = output_csv or (settings.reference_dir / "lahore_landmarks.csv")
    local_pbf = settings.raw_dir / "pakistan-latest.osm.pbf"

    records: list[dict[str, Any]] = []
    if local_pbf.exists():
        logger.info("Extracting Lahore landmarks from local PBF %s", local_pbf)
        pts = pyogrio.read_dataframe(
            local_pbf,
            layer="points",
            bbox=bbox,
            where="name IS NOT NULL",
            columns=["osm_id", "name", "other_tags"],
        )
        for _, row in pts.iterrows():
            name = row.get("name")
            if not isinstance(name, str) or not name.strip():
                continue
            tags = _parse_other_tags(row.get("other_tags"))
            cat = None
            if tags.get("shop") == "mall":
                cat = "mall"
            elif tags.get("amenity") == "hospital":
                cat = "hospital"
            elif tags.get("amenity") == "university":
                cat = "university"
            elif tags.get("amenity") == "marketplace":
                cat = "market"
            elif tags.get("leisure") == "park":
                cat = "park"
            elif tags.get("public_transport") == "station" or tags.get("railway") == "station":
                cat = "transit"
            elif tags.get("commercial"):
                cat = "commercial"
            if cat is None or row.geometry is None or row.geometry.is_empty:
                continue
            c = row.geometry.centroid
            records.append(
                {
                    "landmark_id": f"OSM-{cat[:3].upper()}-{row['osm_id']}"[:40],
                    "name": name.strip(),
                    "normalized_name": name.strip().lower(),
                    "category": cat,
                    "latitude": round(float(c.y), 6),
                    "longitude": round(float(c.x), 6),
                }
            )
    else:
        ox.settings.use_cache = True
        ox.settings.cache_folder = str(settings.cache_dir / "osmnx")
        ox.settings.requests_timeout = 90
        tag_map: dict[str, dict[str, Any]] = {
            "mall": {"shop": "mall"},
            "hospital": {"amenity": "hospital"},
            "university": {"amenity": "university"},
            "market": {"amenity": "marketplace"},
            "park": {"leisure": "park"},
            "transit": {"public_transport": "station"},
            "commercial": {"commercial": True},
        }
        for category, tags in tag_map.items():
            try:
                gdf = ox.features_from_bbox(bbox=bbox, tags=tags)  # type: ignore[arg-type]
                if gdf.empty:
                    continue
                gdf = gdf.to_crs(settings.lahore_crs_geo)
                for idx, row in gdf.iterrows():
                    name = row.get("name")
                    if not isinstance(name, str) or not name.strip():
                        continue
                    geom = row.geometry
                    if geom is None or geom.is_empty:
                        continue
                    centroid = geom.centroid
                    osm_id = f"OSM-{category[:3].upper()}-{str(idx[1]) if isinstance(idx, tuple) else str(idx)}"
                    records.append(
                        {
                            "landmark_id": osm_id[:40],
                            "name": name.strip(),
                            "normalized_name": name.strip().lower(),
                            "category": category,
                            "latitude": round(float(centroid.y), 6),
                            "longitude": round(float(centroid.x), 6),
                        }
                    )
            except Exception as exc:
                logger.warning("Skipping landmark category %s: %s", category, exc)

    df = pd.DataFrame(records).drop_duplicates(subset=["normalized_name", "category"])
    csv_out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(csv_out, index=False, encoding="utf-8")
    logger.info("Extracted %d Lahore landmarks to %s", len(df), csv_out)
    return df
