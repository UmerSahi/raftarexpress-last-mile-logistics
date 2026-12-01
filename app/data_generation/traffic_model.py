"""Spatio-temporal traffic & weather multiplier simulation for Lahore."""

from __future__ import annotations

from datetime import datetime

import numpy as np
import pandas as pd

from app.data_generation.demand_model import PKT, DayScenario

# Higher-congestion inner-city / arterial hubs
CONGESTED_HUBS = {"HUB-LHR-02", "HUB-LHR-08", "HUB-LHR-11", "HUB-LHR-07"}


def compute_traffic_multipliers(
    hours: np.ndarray,
    hub_ids: np.ndarray,
    scenario: DayScenario,
    rng: np.random.Generator,
) -> np.ndarray:
    """Compute per-order traffic multiplier from hour, geography, weather, and peak conditions."""
    base = np.ones(len(hours), dtype=np.float64)

    # Lunch & evening rush hour multipliers
    lunch_mask = (hours >= 12) & (hours <= 14)
    evening_mask = (hours >= 18) & (hours <= 21)
    base[lunch_mask] *= 1.25
    base[evening_mask] *= 1.48 if not scenario.is_weekend else 1.32

    if scenario.is_ramadan:
        iftar_mask = (hours >= 17) & (hours <= 19)
        base[iftar_mask] *= 1.35

    # Area congestion
    congested_mask = np.isin(hub_ids, list(CONGESTED_HUBS))
    base[congested_mask] *= 1.18

    # Weather penalty
    if scenario.rain_intensity == "light_rain":
        base *= 1.22
    elif scenario.rain_intensity == "heavy_rain":
        base *= 1.48

    # Realistic stochastic noise
    noise = rng.normal(1.0, 0.08, size=len(hours))
    return np.clip(base * noise, 1.0, 2.8)


def generate_traffic_observations_for_day(
    scenario: DayScenario,
    h3_cells: list[str],
    rng: np.random.Generator,
) -> pd.DataFrame:
    """Generate hourly H3 traffic observations for a single day."""
    rows = []
    weather = scenario.rain_intensity if scenario.is_rain else "clear"
    for hour in range(24):
        ts = datetime(
            scenario.calendar_date.year,
            scenario.calendar_date.month,
            scenario.calendar_date.day,
            hour,
            0,
            0,
            tzinfo=PKT,
        )
        peak_factor = 1.45 if 18 <= hour <= 21 else (1.22 if 12 <= hour <= 14 else 1.0)
        weather_factor = 1.40 if weather == "heavy_rain" else (1.18 if weather == "light_rain" else 1.0)
        mults = np.clip(
            peak_factor * weather_factor * rng.normal(1.0, 0.1, size=len(h3_cells)),
            1.0,
            2.8,
        )
        for cell, mult in zip(h3_cells, mults, strict=False):
            if mult >= 1.75:
                cat = "severe"
            elif mult >= 1.40:
                cat = "heavy"
            elif mult >= 1.15:
                cat = "moderate"
            else:
                cat = "free_flow"
            rows.append(
                {
                    "observed_at": ts,
                    "h3_index": cell,
                    "traffic_multiplier": round(float(mult), 3),
                    "weather_condition": weather,
                    "congestion_category": cat,
                }
            )
    return pd.DataFrame(rows)
