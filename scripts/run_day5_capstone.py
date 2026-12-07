"""Execute Day 5 Capstone: 800-rider/25k-order load test, CEO financial impact (PKR), and A/B test design."""

from __future__ import annotations

import json
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from app.core.config import get_settings
from app.core.logging import get_logger
from app.realtime.dispatcher import run_realtime_load_test
from app.realtime.impact import compute_platform_impact

logger = get_logger(__name__)


def run_all_day5() -> dict[str, Any]:
    settings = get_settings()
    figures_dir = settings.reports_dir / "figures"
    metrics_dir = settings.reports_dir / "metrics"
    figures_dir.mkdir(parents=True, exist_ok=True)
    metrics_dir.mkdir(parents=True, exist_ok=True)

    logger.info("Running Day 5 load test: 25,000 orders/day & 800 riders @ 10s ping cadence...")
    load_test = run_realtime_load_test(
        n_orders_day=25000,
        n_riders=800,
        ping_interval_s=10,
        ping_rounds=5,
        dispatch_burst=800,
    )

    logger.info("Computing Current Operations vs RaftarExpress PKR savings & A/B test design...")
    impact = compute_platform_impact(daily_orders=25000)

    payload = {
        "load_test": load_test,
        **impact,
    }
    (metrics_dir / "day5_capstone.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")

    # Figure 1: Monthly PKR Savings Breakdown (Conservative 50% vs Full Rollout)
    sav = impact["savings_pkr"]
    categories = ["Fuel Saved", "Failed COD Saved", "Fleet Capacity"]
    full_m = [
        sav["monthly_fuel_pkr"] / 1e6,
        sav["monthly_cod_pkr"] / 1e6,
        sav["monthly_fleet_capacity_pkr"] / 1e6,
    ]
    cons_m = [v * 0.5 for v in full_m]

    fig, ax = plt.subplots(figsize=(8.6, 4.6))
    x = range(len(categories))
    ax.bar([i - 0.18 for i in x], full_m, width=0.35, color="#1e6b43", label="Full Rollout (Million PKR/mo)")
    ax.bar([i + 0.18 for i in x], cons_m, width=0.35, color="#c8431d", label="Conservative 50% Pilot (Million PKR/mo)")
    ax.set_xticks(list(x))
    ax.set_xticklabels(categories)
    ax.set_ylabel("Estimated Monthly Savings (PKR Millions)")
    ax.set_title(
        f"RaftarExpress Monthly Impact at 25k Orders/Day (Total: PKR {sav['total_monthly_full_pkr'] / 1e6:.2f}M/mo)"
    )
    ax.legend(loc="upper right")
    fig.tight_layout()
    fig.savefig(figures_dir / "day5_monthly_pkr_savings.png", dpi=150)
    plt.close(fig)

    # Figure 2: Load Test Headroom (Required vs Achieved)
    fig, ax = plt.subplots(figsize=(8.4, 4.4))
    metrics_lbl = ["GPS Pings/sec\n(800 riders / 10s)", "Dispatches/sec\n(25k orders/day peak)"]
    req_vals = [
        load_test["required_sustained_ping_rate_per_s"],
        load_test["required_peak_dispatch_rate_per_s"],
    ]
    ach_vals = [
        load_test["achieved_ping_throughput_per_s"],
        load_test["achieved_dispatch_throughput_per_s"],
    ]
    ax.bar([0 - 0.18, 1 - 0.18], req_vals, width=0.35, color="#5a5e58", label="Required SLA Rate")
    ax.bar([0 + 0.18, 1 + 0.18], ach_vals, width=0.35, color="#1e6b43", label="Measured Achieved Rate")
    ax.set_yscale("log")
    ax.set_xticks([0, 1])
    ax.set_xticklabels(metrics_lbl)
    ax.set_ylabel("Throughput (events/sec, log scale)")
    ax.set_title("Day 5 Real-Time Engine Load Test: Required vs Measured Throughput")
    ax.legend(loc="upper right")
    fig.tight_layout()
    fig.savefig(figures_dir / "day5_impact_comparison.png", dpi=150)
    plt.close(fig)

    cmp_rows = "\n".join(
        f"| {r['metric']} | {r['current_ops']} | {r['raftarexpress']} | **{r['delta']}** | {r['source']} |"
        for r in impact["comparison_table"]
    )
    ab = impact["ab_test_design"]

    report_md = f"""# RaftarExpress — Day 5 Capstone: Real-Time System, Impact Evaluation & Handover

## 1. Real-Time Tracking, Dispatch & Load Test (`800 Riders @ 10s`, `25,000 Orders/Day`)
- **State Store & Streaming Bus**: Redis Hash (`riders:live`) + in-memory fallback with Kafka-topic streams (`gps.pings`, `dispatch.events`, `eta.updates`, `geofence.alerts`) and live WebSocket push (`/ws/tracking`).
- **GPS Ping Load Test**: `{load_test['total_gps_pings_executed']}` pings across `800` riders in `{load_test['gps_ping_wall_time_s']}s` -> **`{load_test['achieved_ping_throughput_per_s']} pings/sec`** (Required steady rate: `{load_test['required_sustained_ping_rate_per_s']} pings/sec` -> **`{load_test['ping_headroom_factor']}x` headroom**).
- **Ping Latency**: `p50 = {load_test['ping_latency_ms']['p50']} ms`, `p95 = {load_test['ping_latency_ms']['p95']} ms`, `p99 = {load_test['ping_latency_ms']['p99']} ms`.
- **Order Dispatch Load Test**: `{load_test['total_dispatches_executed']}` dispatches in `{load_test['dispatch_wall_time_s']}s` -> **`{load_test['achieved_dispatch_throughput_per_s']} dispatches/sec`** (`p95 = {load_test['dispatch_latency_ms']['p95']} ms` vs `<50 ms` target).
- **Geofencing (`150 m` radius)**: `{load_test['geofences_triggered_in_test']}/25` automated `GEOFENCE_ARRIVAL` alerts verified.
- **Load Test Verdict**: **`{'PASSED' if load_test['sla_passed'] else 'FAILED'}`**

## 2. Current Operations vs RaftarExpress Platform Impact
| Metric | Current Operations | RaftarExpress Platform | Delta | Measured Evidence |
| :--- | :---: | :---: | :---: | :--- |
{cmp_rows}

## 3. Estimated Financial Savings in PKR (`25,000 Orders/Day` / `750,000 Orders/Month`)
- **Daily / Monthly Distance Saved**: `{sav['daily_km_saved']:,} km/day` (**`{int(sav['monthly_km_saved']):,} km/month`**)
- **Monthly Fuel Saved (`45 km/L @ PKR 260/L`)**: **`{int(sav['monthly_fuel_litres_saved']):,} L`** -> **PKR `{sav['monthly_fuel_pkr']:,}` / month**
- **Monthly Failed COD Savings (`PKR 180/return`)**: **PKR `{sav['monthly_cod_pkr']:,}` / month**
- **Fleet Capacity Freed**: **PKR `{sav['monthly_fleet_capacity_pkr']:,}` / month** (allows scaling volume or maintaining peak buffers without hiring additional riders)
- **Total Estimated Monthly Savings (Full Rollout)**: **PKR `{sav['total_monthly_full_pkr']:,}` / month** (**PKR `{sav['total_annual_full_pkr']:,}` / year**)
- **Conservative 50% Phase-1 Pilot Estimate**: **PKR `{sav['total_monthly_conservative_50pct_pkr']:,}` / month** (**PKR `{sav['total_annual_conservative_50pct_pkr']:,}` / year**)

## 4. Production A/B Test Design
- **Methodology**: {ab['design_type']} with `{ab['washout_period_min']}-minute` washout windows to prevent rider-pool interference.
- **Power Calculation (`alpha={ab['alpha']}`, `power={ab['power']}`, `MDE={ab['mde_late_rate_pp']} pp`)**: `{ab['unadjusted_orders_per_arm']:,}` unadjusted orders/arm x `{ab['switchback_design_effect']}` cluster design effect = **`{ab['clustered_orders_per_arm']:,}` orders/arm** (**`{ab['recommended_duration_days']}` days recommended** across all 12 Lahore hubs).
- **Guardrails**: {', '.join(ab['guardrails'])}.
- **Rollback Trigger**: {ab['rollback_trigger']}
"""
    (settings.reports_dir / "DAY5_CAPSTONE_REPORT.md").write_text(report_md, encoding="utf-8")
    logger.info("Day 5 Capstone complete: Full monthly savings PKR %s", f"{sav['total_monthly_full_pkr']:,}")
    return payload


if __name__ == "__main__":
    run_all_day5()
