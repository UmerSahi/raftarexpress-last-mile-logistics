"""Synthetic fleet generator for 800 Lahore riders across 12 hubs and shifts."""

from __future__ import annotations

import numpy as np
import pandas as pd

from app.data_generation.demand_model import HUB_DEMAND_WEIGHTS, LAHORE_HUBS
from app.geospatial.h3_indexer import lat_lon_to_h3

SHIFTS = [
    ("morning", 8, 16, 0.30),
    ("afternoon", 12, 20, 0.32),
    ("evening", 15, 23, 0.30),
    ("ramadan_night", 18, 2, 0.08),
]


def generate_riders(
    n_riders: int = 800,
    seed: int = 42,
    h3_resolution: int = 8,
) -> pd.DataFrame:
    """Generate a reproducible fleet of riders distributed across Lahore hubs."""
    rng = np.random.default_rng(seed)
    hub_indices = rng.choice(len(LAHORE_HUBS), size=n_riders, p=HUB_DEMAND_WEIGHTS)
    shift_probs = [s[3] for s in SHIFTS]
    shift_indices = rng.choice(len(SHIFTS), size=n_riders, p=shift_probs)
    vehicles = rng.choice(["motorcycle", "bicycle", "van"], size=n_riders, p=[0.92, 0.03, 0.05])

    rows = []
    for i in range(n_riders):
        hub = LAHORE_HUBS[int(hub_indices[i])]
        shift_name, s_start, s_end, _ = SHIFTS[int(shift_indices[i])]
        lat = round(float(hub["latitude"]) + float(rng.normal(0, 0.012)), 6)
        lon = round(float(hub["longitude"]) + float(rng.normal(0, 0.012)), 6)
        rows.append(
            {
                "rider_id": f"RDR-{i + 1:04d}",
                "hub_id": hub["hub_id"],
                "vehicle_type": str(vehicles[i]),
                "shift_name": shift_name,
                "shift_start_hour": s_start,
                "shift_end_hour": s_end,
                "is_available": bool(rng.random() < 0.92),
                "historical_utilisation": round(float(np.clip(rng.normal(0.68, 0.14), 0.15, 0.98)), 3),
                "home_latitude": lat,
                "home_longitude": lon,
                "h3_index": lat_lon_to_h3(lat, lon, h3_resolution),
            }
        )
    return pd.DataFrame(rows)
