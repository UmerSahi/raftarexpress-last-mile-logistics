"""Lahore hubs, temporal demand curves (lunch/dinner/Ramadan/rain/sales), and order sampling."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta, timezone
from typing import Any

import numpy as np
import pandas as pd

from app.geospatial.h3_indexer import lat_lon_to_h3

PKT = timezone(timedelta(hours=5))

LAHORE_HUBS: list[dict[str, Any]] = [
    {"hub_id": "HUB-LHR-01", "hub_name": "DHA Phase 5 Hub", "area_name": "DHA", "latitude": 31.4697, "longitude": 74.4090, "operational_capacity": 3200},
    {"hub_id": "HUB-LHR-02", "hub_name": "Gulberg III Hub", "area_name": "Gulberg", "latitude": 31.5112, "longitude": 74.3425, "operational_capacity": 3400},
    {"hub_id": "HUB-LHR-03", "hub_name": "Johar Town Hub", "area_name": "Johar Town", "latitude": 31.4673, "longitude": 74.2659, "operational_capacity": 3100},
    {"hub_id": "HUB-LHR-04", "hub_name": "Model Town Hub", "area_name": "Model Town", "latitude": 31.4835, "longitude": 74.3274, "operational_capacity": 2600},
    {"hub_id": "HUB-LHR-05", "hub_name": "Bahria Town Hub", "area_name": "Bahria Town", "latitude": 31.3688, "longitude": 74.1806, "operational_capacity": 2400},
    {"hub_id": "HUB-LHR-06", "hub_name": "Cantt Cavalry Hub", "area_name": "Cantt", "latitude": 31.5190, "longitude": 74.3780, "operational_capacity": 2500},
    {"hub_id": "HUB-LHR-07", "hub_name": "Allama Iqbal Town Hub", "area_name": "Iqbal Town", "latitude": 31.5126, "longitude": 74.2836, "operational_capacity": 2600},
    {"hub_id": "HUB-LHR-08", "hub_name": "Walled City Hub", "area_name": "Walled City", "latitude": 31.5820, "longitude": 74.3145, "operational_capacity": 2200},
    {"hub_id": "HUB-LHR-09", "hub_name": "Township Hub", "area_name": "Township", "latitude": 31.4545, "longitude": 74.3025, "operational_capacity": 2100},
    {"hub_id": "HUB-LHR-10", "hub_name": "Shahdara Hub", "area_name": "Shahdara", "latitude": 31.6175, "longitude": 74.2940, "operational_capacity": 1700},
    {"hub_id": "HUB-LHR-11", "hub_name": "Shadman Hub", "area_name": "Shadman", "latitude": 31.5390, "longitude": 74.3310, "operational_capacity": 2000},
    {"hub_id": "HUB-LHR-12", "hub_name": "Sabzazar Hub", "area_name": "Sabzazar", "latitude": 31.5150, "longitude": 74.2540, "operational_capacity": 1800},
]

HUB_DEMAND_WEIGHTS = np.array([0.12, 0.13, 0.12, 0.09, 0.08, 0.09, 0.09, 0.07, 0.07, 0.04, 0.05, 0.05])


@dataclass(frozen=True)
class DayScenario:
    """Operational scenario flags for a single simulated day."""

    day_index: int
    calendar_date: date
    is_weekend: bool
    is_ramadan: bool
    is_rain: bool
    rain_intensity: str  # none | light_rain | heavy_rain
    sale_type: str  # none | flash_sale | weekend_promo | mega_sale
    demand_multiplier: float
    speed_multiplier: float


def build_hubs_dataframe(h3_resolution: int = 8) -> pd.DataFrame:
    """Create the 12 Lahore fulfillment hubs DataFrame."""
    rows = []
    for hub in LAHORE_HUBS:
        rows.append(
            {
                **hub,
                "h3_index": lat_lon_to_h3(hub["latitude"], hub["longitude"], h3_resolution),
                "open_hour": 7,
                "close_hour": 23,
            }
        )
    return pd.DataFrame(rows)


def build_operational_calendar(
    start_date: date,
    num_days: int,
    ramadan_start_day: int,
    ramadan_end_day: int,
    rng: np.random.Generator,
) -> list[DayScenario]:
    """Build daily scenarios covering weekends, configurable Ramadan, rain, and sale days."""
    scenarios: list[DayScenario] = []
    for d in range(num_days):
        cur_date = start_date + timedelta(days=d)
        is_weekend = cur_date.weekday() in (5, 6)
        is_ramadan = ramadan_start_day <= d <= ramadan_end_day

        rain_roll = float(rng.random())
        if rain_roll < 0.04:
            is_rain, rain_intensity, speed_mult = True, "heavy_rain", 0.65
        elif rain_roll < 0.11:
            is_rain, rain_intensity, speed_mult = True, "light_rain", 0.80
        else:
            is_rain, rain_intensity, speed_mult = False, "none", 1.0

        sale_type = "none"
        demand_mult = 1.10 if is_weekend else 1.0
        if d in (14, 44):
            sale_type, demand_mult = "mega_sale", demand_mult * 1.45
        elif d in (7, 21, 35, 52):
            sale_type, demand_mult = "flash_sale", demand_mult * 1.25
        elif is_weekend and d % 14 in (5, 6):
            sale_type, demand_mult = "weekend_promo", demand_mult * 1.15

        if is_ramadan:
            demand_mult *= 1.08

        scenarios.append(
            DayScenario(
                day_index=d,
                calendar_date=cur_date,
                is_weekend=is_weekend,
                is_ramadan=is_ramadan,
                is_rain=is_rain,
                rain_intensity=rain_intensity,
                sale_type=sale_type,
                demand_multiplier=round(demand_mult, 3),
                speed_multiplier=speed_mult,
            )
        )
    return scenarios


def hourly_demand_weights(is_ramadan: bool, is_weekend: bool) -> np.ndarray:
    """Return 24-hour normalized probability weights for order timestamps."""
    if is_ramadan:
        # Suhoor (02-04), low daytime, strong Iftar surge (17-19), post-Taraweeh dinner (21-23)
        weights = np.array([
            0.025, 0.020, 0.045, 0.055, 0.020, 0.010,
            0.010, 0.012, 0.018, 0.022, 0.025, 0.028,
            0.030, 0.032, 0.035, 0.040, 0.065, 0.115,
            0.125, 0.075, 0.060, 0.055, 0.045, 0.033,
        ])
    else:
        # Morning baseline, Lunch peak (11:30-14:30 -> 11-14), Dinner peak (18:30-22:30 -> 18-22)
        weights = np.array([
            0.010, 0.006, 0.004, 0.004, 0.004, 0.006,
            0.012, 0.022, 0.035, 0.042, 0.048, 0.068,
            0.082, 0.078, 0.058, 0.042, 0.040, 0.052,
            0.085, 0.105, 0.098, 0.068, 0.022, 0.015,
        ])
    if is_weekend:
        # Shift slightly later into the evening
        weights = np.roll(weights, 1)
    return weights / weights.sum()
