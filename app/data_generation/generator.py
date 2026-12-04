"""Batched, seed-reproducible synthetic logistics data generator (up to 1.5M orders)."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import h3
import numpy as np
import pandas as pd

from app.core.config import get_settings
from app.core.logging import get_logger
from app.data_generation.cod_model import simulate_cod_refusals
from app.data_generation.demand_model import (
    HUB_DEMAND_WEIGHTS,
    LAHORE_HUBS,
    PKT,
    DayScenario,
    build_hubs_dataframe,
    build_operational_calendar,
    hourly_demand_weights,
)
from app.data_generation.rider_model import generate_riders
from app.data_generation.traffic_model import (
    compute_traffic_multipliers,
    generate_traffic_observations_for_day,
)
from app.geospatial.road_network import haversine_km

logger = get_logger(__name__)

STREETS = ["Main Boulevard", "Street 4", "Street 8", "Street 12", "Canal Bank Road", "Commercial Avenue"]
BLOCKS = ["A", "B", "C", "D", "H", "K", "M"]
SEGMENTS = ["reliable", "new_user", "price_sensitive", "impatient"]
SEGMENT_PROBS = [0.48, 0.22, 0.18, 0.12]


class SyntheticLogisticsGenerator:
    """Scalable, batched synthetic data generator for RaftarExpress."""

    def __init__(
        self,
        daily_orders: int = 500,
        num_days: int = 7,
        num_riders: int = 80,
        seed: int = 42,
        h3_resolution: int = 8,
        ramadan_start_day: int = 45,
        ramadan_end_day: int = 59,
        start_date: date = date(2026, 9, 1),
    ) -> None:
        self.daily_orders = daily_orders
        self.num_days = num_days
        self.num_riders = num_riders
        self.seed = seed
        self.h3_resolution = h3_resolution
        self.ramadan_start_day = ramadan_start_day
        self.ramadan_end_day = ramadan_end_day
        self.start_date = start_date
        self.rng = np.random.default_rng(seed)

    def _generate_day_batch(
        self,
        scenario: DayScenario,
        hubs_df: pd.DataFrame,
        riders_df: pd.DataFrame,
        order_offset: int,
    ) -> tuple[pd.DataFrame, pd.DataFrame]:
        n_orders = max(1, int(round(self.daily_orders * scenario.demand_multiplier)))
        hub_idx = self.rng.choice(len(LAHORE_HUBS), size=n_orders, p=HUB_DEMAND_WEIGHTS)

        hub_ids = np.array([LAHORE_HUBS[i]["hub_id"] for i in hub_idx])
        hub_areas = np.array([LAHORE_HUBS[i]["area_name"] for i in hub_idx])
        hub_lats = np.array([LAHORE_HUBS[i]["latitude"] for i in hub_idx])
        hub_lons = np.array([LAHORE_HUBS[i]["longitude"] for i in hub_idx])

        # Destination coordinates clustered around each hub (sigma ~ 2.2 km)
        dest_lats = np.round(hub_lats + self.rng.normal(0.0, 0.018, size=n_orders), 6)
        dest_lons = np.round(hub_lons + self.rng.normal(0.0, 0.018, size=n_orders), 6)
        h3_indices = np.array(
            [h3.latlng_to_cell(float(la), float(lo), self.h3_resolution) for la, lo in zip(dest_lats, dest_lons, strict=False)]
        )

        # Timestamps from hourly demand curve
        hour_probs = hourly_demand_weights(scenario.is_ramadan, scenario.is_weekend)
        hours = self.rng.choice(24, size=n_orders, p=hour_probs)
        minutes = self.rng.integers(0, 60, size=n_orders)
        seconds = self.rng.integers(0, 60, size=n_orders)

        base_dt = datetime(
            scenario.calendar_date.year,
            scenario.calendar_date.month,
            scenario.calendar_date.day,
            tzinfo=PKT,
        )
        order_ts = [
            base_dt + timedelta(hours=int(h), minutes=int(m), seconds=int(s))
            for h, m, s in zip(hours, minutes, seconds, strict=False)
        ]

        # Assign available riders from matching hub (fallback to any available rider)
        avail_riders = riders_df[riders_df["is_available"]]
        riders_by_hub = {
            hid: grp["rider_id"].to_numpy()
            for hid, grp in avail_riders.groupby("hub_id")
        }
        all_avail_ids = avail_riders["rider_id"].to_numpy()
        assigned_riders = np.empty(n_orders, dtype=object)
        for idx in range(n_orders):
            pool = riders_by_hub.get(hub_ids[idx], all_avail_ids)
            assigned_riders[idx] = pool[int(self.rng.integers(0, len(pool)))]

        # Order value & payment method (78% COD)
        order_values = np.round(np.exp(self.rng.normal(7.45, 0.65, size=n_orders)), 2)
        order_values = np.clip(order_values, 250.0, 35000.0)
        payment_methods = np.where(self.rng.random(size=n_orders) < 0.78, "COD", "PREPAID")
        cod_amounts = np.where(payment_methods == "COD", order_values, 0.0)
        segments = self.rng.choice(SEGMENTS, size=n_orders, p=SEGMENT_PROBS)

        # Synthetic Pakistani addresses
        house_nums = self.rng.integers(1, 350, size=n_orders)
        street_picks = self.rng.choice(STREETS, size=n_orders)
        block_picks = self.rng.choice(BLOCKS, size=n_orders)
        addresses = [
            f"House {int(h)}, {st}, Block {blk}, {area}, Lahore"
            for h, st, blk, area in zip(house_nums, street_picks, block_picks, hub_areas, strict=False)
        ]

        # Road distance & travel duration
        straight_kms = np.array(
            [
                haversine_km(float(hla), float(hlo), float(dla), float(dlo))
                for hla, hlo, dla, dlo in zip(hub_lats, hub_lons, dest_lats, dest_lons, strict=False)
            ]
        )
        detour_factors = np.clip(self.rng.normal(1.36, 0.14, size=n_orders), 1.08, 2.2)
        road_kms = np.round(np.maximum(straight_kms * detour_factors, 0.35), 3)

        traffic_mults = compute_traffic_multipliers(hours, hub_ids, scenario, self.rng)
        est_duration_min = np.round(6.0 + (road_kms / 26.0) * 60.0, 2)
        actual_duration_min = np.round(
            np.maximum(4.0, (6.0 + (road_kms / (26.0 * scenario.speed_multiplier)) * 60.0 * traffic_mults) + self.rng.normal(0.0, 3.0, size=n_orders)),
            2,
        )
        delay_min = actual_duration_min - est_duration_min

        # Delivery outcomes & COD refusals
        area_risk = np.where(np.isin(hub_ids, ["HUB-LHR-08", "HUB-LHR-10"]), 0.22, -0.05)
        cod_refused = simulate_cod_refusals(
            payment_methods=payment_methods,
            order_values_pkr=order_values,
            delay_minutes=delay_min,
            hours=hours,
            customer_segments=segments,
            area_risk_offsets=area_risk,
            rng=self.rng,
        )

        fail_prob = 0.045 if not scenario.is_rain else 0.085
        rand_outcome = self.rng.random(size=n_orders)
        outcomes = np.empty(n_orders, dtype=object)
        statuses = np.empty(n_orders, dtype=object)
        failure_reasons = np.full(n_orders, None, dtype=object)

        for idx in range(n_orders):
            if cod_refused[idx]:
                outcomes[idx] = "cod_refused"
                statuses[idx] = "cod_refused"
                failure_reasons[idx] = "Customer refused COD payment"
            elif rand_outcome[idx] < fail_prob * 0.45:
                outcomes[idx] = "cancelled"
                statuses[idx] = "cancelled"
                failure_reasons[idx] = "Cancelled before delivery"
            elif rand_outcome[idx] < fail_prob:
                outcomes[idx] = "failed_address"
                statuses[idx] = "failed"
                failure_reasons[idx] = "Incomplete or unreachable address"
            elif delay_min[idx] > 8.0:
                outcomes[idx] = "delivered_late"
                statuses[idx] = "delivered"
            else:
                outcomes[idx] = "delivered_on_time"
                statuses[idx] = "delivered"

        dispatch_ts = [ts + timedelta(minutes=int(self.rng.integers(2, 10))) for ts in order_ts]
        pickup_ts = [dts + timedelta(minutes=int(self.rng.integers(2, 8))) for dts in dispatch_ts]
        delivery_ts = [
            pts + timedelta(minutes=float(dur)) if st != "cancelled" else None
            for pts, dur, st in zip(pickup_ts, actual_duration_min, statuses, strict=False)
        ]

        order_ids = [f"ORD-{scenario.day_index:02d}-{order_offset + idx + 1:07d}" for idx in range(n_orders)]
        delivery_ids = [f"DLV-{scenario.day_index:02d}-{order_offset + idx + 1:07d}" for idx in range(n_orders)]

        orders_df = pd.DataFrame(
            {
                "order_id": order_ids,
                "order_timestamp": order_ts,
                "customer_address": addresses,
                "customer_segment": segments,
                "dest_latitude": dest_lats,
                "dest_longitude": dest_lons,
                "hub_id": hub_ids,
                "rider_id": assigned_riders,
                "order_value_pkr": order_values,
                "payment_method": payment_methods,
                "cod_amount_pkr": cod_amounts,
                "h3_index": h3_indices,
                "delivery_status": statuses,
            }
        )

        deliveries_df = pd.DataFrame(
            {
                "delivery_id": delivery_ids,
                "order_id": order_ids,
                "rider_id": assigned_riders,
                "dispatch_timestamp": dispatch_ts,
                "pickup_timestamp": pickup_ts,
                "delivery_timestamp": delivery_ts,
                "estimated_duration_min": est_duration_min,
                "actual_duration_min": np.where(statuses != "cancelled", actual_duration_min, np.nan),
                "road_distance_km": road_kms,
                "delivery_outcome": outcomes,
                "failure_reason": failure_reasons,
                "cod_refused": cod_refused,
            }
        )
        return orders_df, deliveries_df

    def generate_to_directory(self, output_dir: Path | None = None) -> dict[str, Any]:
        """Generate all entities in daily batches and save compressed Parquet/CSV files."""
        settings = get_settings()
        out = output_dir or settings.synthetic_dir
        out.mkdir(parents=True, exist_ok=True)
        orders_dir = out / "orders_batches"
        deliveries_dir = out / "deliveries_batches"
        orders_dir.mkdir(exist_ok=True)
        deliveries_dir.mkdir(exist_ok=True)

        hubs_df = build_hubs_dataframe(self.h3_resolution)
        riders_df = generate_riders(self.num_riders, seed=self.seed, h3_resolution=self.h3_resolution)
        hubs_df.to_parquet(out / "hubs.parquet", index=False)
        riders_df.to_parquet(out / "riders.parquet", index=False)

        calendar = build_operational_calendar(
            self.start_date,
            self.num_days,
            self.ramadan_start_day,
            self.ramadan_end_day,
            self.rng,
        )
        events_df = pd.DataFrame(
            [
                {
                    "event_date": s.calendar_date,
                    "event_type": "ramadan" if s.is_ramadan else (s.sale_type if s.sale_type != "none" else ("rain" if s.is_rain else "normal")),
                    "description": f"rain={s.rain_intensity}, sale={s.sale_type}, ramadan={s.is_ramadan}",
                    "demand_multiplier": s.demand_multiplier,
                    "speed_multiplier": s.speed_multiplier,
                }
                for s in calendar
            ]
        )
        events_df.to_parquet(out / "operational_events.parquet", index=False)

        total_orders = 0
        total_cod_refusals = 0
        unique_h3: set[str] = set(hubs_df["h3_index"].tolist())

        for scenario in calendar:
            orders_df, deliveries_df = self._generate_day_batch(scenario, hubs_df, riders_df, total_orders)
            orders_df.to_parquet(orders_dir / f"orders_day_{scenario.day_index:02d}.parquet", index=False)
            deliveries_df.to_parquet(deliveries_dir / f"deliveries_day_{scenario.day_index:02d}.parquet", index=False)
            total_orders += len(orders_df)
            total_cod_refusals += int(deliveries_df["cod_refused"].sum())
            unique_h3.update(orders_df["h3_index"].unique().tolist())

        # Generate sample traffic observations for active H3 cells (capped to top 80 cells to keep size lean)
        top_h3 = sorted(unique_h3)[:80]
        traffic_frames = [generate_traffic_observations_for_day(s, top_h3, self.rng) for s in calendar]
        traffic_df = pd.concat(traffic_frames, ignore_index=True)
        traffic_df.to_parquet(out / "traffic_observations.parquet", index=False)

        summary = {
            "mode": "production" if self.daily_orders >= 25000 else "development",
            "seed": self.seed,
            "num_days": self.num_days,
            "hubs_count": len(hubs_df),
            "riders_count": len(riders_df),
            "total_orders_generated": total_orders,
            "total_deliveries_generated": total_orders,
            "total_cod_refusals": total_cod_refusals,
            "unique_h3_cells": len(unique_h3),
            "traffic_observations": len(traffic_df),
            "output_dir": out.relative_to(settings.base_dir).as_posix() if out.is_relative_to(settings.base_dir) else out.name,
        }
        (out / "generation_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        logger.info("Synthetic generation complete: %s", summary)
        return summary
