"""Run all Day 2 ML & Forecasting pipelines and generate the evaluation report."""

from __future__ import annotations

import json
from typing import Any

import matplotlib
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from app.core.config import get_settings
from app.core.logging import get_logger
from app.ml.cod_risk import train_and_evaluate_cod_risk
from app.ml.demand_forecast import train_and_evaluate_demand_forecast
from app.ml.eta_model import train_and_evaluate_eta
from app.ml.features import load_ml_dataset
from app.ml.prep_time import train_and_evaluate_prep_time

logger = get_logger(__name__)


def run_all_day2() -> dict[str, Any]:
    settings = get_settings()
    logger.info("Loading 60-day dataset for Day 2 ML training & evaluation...")
    df, events = load_ml_dataset(max_days=60, sample_per_day=800, seed=settings.random_seed)

    # Load full order timestamps + H3 cells (3 columns only) for citywide hourly demand WAPE
    full_order_files = sorted((settings.synthetic_dir / "orders_batches").glob("orders_day_*.parquet"))
    full_orders = pd.concat(
        [pd.read_parquet(f, columns=["order_id", "order_timestamp", "h3_index"]) for f in full_order_files],
        ignore_index=True,
    )

    logger.info("Task 1 & 2: Training leak-free ETA & conformal quantile models on %d rows...", len(df))
    eta_res = train_and_evaluate_eta(df)

    # Aggregate citywide orders to H3 Resolution 7 (parent hexagons) for dense, non-sparse hourly forecasting
    import h3

    full_orders["h3_res7"] = [h3.cell_to_parent(c, 7) for c in full_orders["h3_index"]]
    full_orders_res7 = full_orders.drop(columns=["h3_index"]).rename(columns={"h3_res7": "h3_index"})
    logger.info("Task 3: Training citywide 24h H3 (Res 7) demand forecasting model on %d orders...", len(full_orders_res7))
    demand_res = train_and_evaluate_demand_forecast(full_orders_res7, events, min_cell_orders=30)

    logger.info("Task 4: Training COD failed-delivery risk classifier + SHAP...")
    cod_res = train_and_evaluate_cod_risk(df)

    logger.info("Task 5: Training Prep-Time model & JIT dispatch simulation...")
    prep_res = train_and_evaluate_prep_time(df)

    results = {
        "eta": eta_res,
        "demand_forecast": demand_res,
        "cod_risk": cod_res,
        "prep_time": prep_res,
    }

    metrics_path = settings.reports_dir / "metrics" / "day2_evaluation.json"
    metrics_path.write_text(json.dumps(results, indent=2), encoding="utf-8")

    # Save ETA model comparison chart
    figures_dir = settings.reports_dir / "figures"
    eta_df = pd.DataFrame(eta_res["model_comparison"])
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.bar(eta_df["model"], eta_df["mae_min"], color=["#7f7f7f", "#1f77b4", "#2ca02c", "#ff7f0e"])
    ax.set_title("Day 2 ETA Model Comparison (MAE in Minutes, Temporal Holdout)")
    ax.set_ylabel("MAE (minutes)")
    fig.tight_layout()
    fig.savefig(figures_dir / "day2_eta_model_comparison.png", dpi=150)
    plt.close(fig)

    # Save SHAP top features chart
    shap_df = pd.DataFrame(cod_res["top_shap_features"]).sort_values("mean_abs_shap")
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.barh(shap_df["feature"], shap_df["mean_abs_shap"], color="#d62728")
    ax.set_title("COD Refusal Risk — Top SHAP Feature Importances")
    ax.set_xlabel("Mean |SHAP value|")
    fig.tight_layout()
    fig.savefig(figures_dir / "day2_cod_shap_importance.png", dpi=150)
    plt.close(fig)

    # Write Markdown Evaluation Report
    eta_rows = "\n".join(
        f"| {r['model']} | {r['mae_min']} | {r['rmse_min']} | {r['within_5min_pct']}% |"
        for r in eta_res["model_comparison"]
    )
    cal = eta_res["quantile_calibration"]
    wape = demand_res["wape_comparison"]
    wape_rows = "\n".join(
        f"| {k} | {v['rows']:,} | {v['seasonal_naive_wape_pct']}% | {v['lightgbm_wape_pct']}% |"
        for k, v in wape.items()
    )

    report_md = f"""# RaftarExpress — Day 2 ML & Forecasting Evaluation Report

## 1. ETA Point Prediction (OSRM Baseline vs ML)
Evaluated on temporal 20% holdout (`{eta_res['test_rows']:,}` deliveries):

| Model | MAE (min) | RMSE (min) | Within ±5 min |
| :--- | :---: | :---: | :---: |
{eta_rows}

## 2. ETA Confidence Intervals (Quantile Regression P10 / P50 / P90)
- **Empirical `<= P10`**: `{cal['empirical_le_p10_pct']}%` (target: 10%)
- **Empirical `<= P50`**: `{cal['empirical_le_p50_pct']}%` (target: 50%)
- **Empirical `<= P90`**: `{cal['empirical_le_p90_pct']}%` (target: 90%)
- **80% Interval Coverage (`[P10, P90]`)**: `{cal['interval_80pct_coverage']}%` (mean width: `{cal['mean_interval_width_min']} min`)
- **Sample Customer Range**: `{eta_res['sample_customer_ranges'][0]['customer_range_msg']}` (Actual: `{eta_res['sample_customer_ranges'][0]['actual_min']} min`)
- **Live Update Example**: `{eta_res['live_update_example']['customer_range_msg']}` (Confidence: `{eta_res['live_update_example']['confidence_level']}`)

## 3. 24-Hour H3 Hourly Demand Forecasting (WAPE)
Evaluated over the final 21 days across all {demand_res['h3_cells_forecasted']} active H3 cells:

| Scenario | Test Rows | Seasonal Naive WAPE | LightGBM WAPE |
| :--- | :---: | :---: | :---: |
{wape_rows}

## 4. COD Failed-Delivery Risk Classifier
- **Test COD Orders**: `{cod_res['test_cod_orders']:,}` (Positive refusal rate: `{cod_res['positive_rate_pct']}%`)
- **Imbalance Handling**: `scale_pos_weight = {cod_res['scale_pos_weight']}`
- **PR-AUC**: `{cod_res['pr_auc']}` | **ROC-AUC**: `{cod_res['roc_auc']}`
- **Recall @ Top 10% Riskiest Orders**: `{round(cod_res['recall_at_top_10_pct'] * 100, 2)}%`
- **Top SHAP Drivers**: {', '.join(f"`{x['feature']}` ({x['mean_abs_shap']})" for x in cod_res['top_shap_features'][:4])}
- **Action Policy Distribution**: {cod_res['risk_tier_distribution']}

## 5. Restaurant Prep-Time & Just-in-Time Dispatch Savings
- **Prep-Time MAE**: `{prep_res['prep_mae_min']} min` (Mean actual prep: `{prep_res['mean_actual_prep_min']} min`)
- **Fixed-Buffer Baseline Wait**: `{prep_res['baseline_fixed_buffer_wait_min']} min/order`
- **ML JIT Dispatch Rider Wait**: `{prep_res['jit_dispatch_wait_min']} min/order`
- **Rider Wait Saved**: **`{prep_res['wait_saved_per_order_min']} min/order`** (`{prep_res['wait_reduction_pct']}%` reduction)
- **Projected Fleet Savings at 25,000 orders/day**: **`{prep_res['projected_daily_hours_saved_at_25k_orders']:,} rider-hours/day`**
"""
    (settings.reports_dir / "DAY2_EVALUATION_REPORT.md").write_text(report_md, encoding="utf-8")
    logger.info("Day 2 evaluation complete. Report saved to reports/DAY2_EVALUATION_REPORT.md")
    return results


if __name__ == "__main__":
    run_all_day2()
