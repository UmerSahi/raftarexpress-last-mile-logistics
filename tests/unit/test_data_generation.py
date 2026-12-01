"""Unit tests for Synthetic Logistics Data Generator."""

from __future__ import annotations

from app.data_generation.generator import SyntheticLogisticsGenerator


def test_synthetic_generator_reproducibility_and_integrity(tmp_path) -> None:
    gen1 = SyntheticLogisticsGenerator(daily_orders=100, num_days=3, num_riders=20, seed=123)
    s1 = gen1.generate_to_directory(tmp_path / "run1")

    gen2 = SyntheticLogisticsGenerator(daily_orders=100, num_days=3, num_riders=20, seed=123)
    s2 = gen2.generate_to_directory(tmp_path / "run2")

    assert s1["total_orders_generated"] == s2["total_orders_generated"]
    assert s1["total_cod_refusals"] == s2["total_cod_refusals"]
    assert s1["riders_count"] == 20
    assert s1["hubs_count"] == 12

    import pandas as pd

    orders = pd.read_parquet(tmp_path / "run1" / "orders_batches" / "orders_day_00.parquet")
    deliveries = pd.read_parquet(tmp_path / "run1" / "deliveries_batches" / "deliveries_day_00.parquet")
    riders = pd.read_parquet(tmp_path / "run1" / "riders.parquet")

    assert set(deliveries["order_id"]) == set(orders["order_id"])
    assert set(orders["rider_id"]).issubset(set(riders["rider_id"]))
    assert (deliveries["pickup_timestamp"] >= deliveries["dispatch_timestamp"]).all()

    # Prepaid orders must never be COD refused
    merged = orders.merge(deliveries, on="order_id")
    prepaid = merged[merged["payment_method"] == "PREPAID"]
    assert not prepaid["cod_refused"].any()
