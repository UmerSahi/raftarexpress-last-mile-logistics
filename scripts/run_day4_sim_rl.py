"""Run Day 4 Digital Twin 10-day policy benchmark, PPO RL training, and Agent/Copilot demos."""

from __future__ import annotations

import json
from typing import Any

from app.agents.ops_copilot import OperationsCopilot
from app.agents.urdulish_agent import UrduLishDeliveryAgent
from app.core.config import get_settings
from app.core.logging import get_logger
from app.simulation.digital_twin import run_10_day_policy_benchmark
from app.simulation.rl_env import train_and_evaluate_ppo

logger = get_logger(__name__)


def run_all_day4() -> dict[str, Any]:
    settings = get_settings()
    metrics_dir = settings.reports_dir / "metrics"
    metrics_dir.mkdir(parents=True, exist_ok=True)

    logger.info("Running 10-day SimPy Digital Twin policy benchmark (Greedy vs Hungarian vs OR-Tools)...")
    sim_res = run_10_day_policy_benchmark(seed=settings.random_seed)

    # Digital Twin validation against historical 60-day EDA
    eda_path = metrics_dir / "eda_summary.json"
    validation: dict[str, Any] = {}
    if eda_path.exists():
        eda = json.loads(eda_path.read_text(encoding="utf-8"))
        hist_dur = eda["delivery_and_cod"]["mean_duration_min"]
        sim_greedy = sim_res["summary"][0]["mean_delivery_min"]
        validation = {
            "historical_mean_delivery_min": hist_dur,
            "simulated_greedy_mean_min": sim_greedy,
            "calibration_diff_min": round(abs(sim_greedy - hist_dur), 2),
        }

    logger.info("Training PPO RL agent on LahoreRepositionEnv...")
    rl_res = train_and_evaluate_ppo(epochs=45, seed=settings.random_seed)

    logger.info("Running UrduLish Delivery Agent & Operations Copilot demo...")
    agent = UrduLishDeliveryAgent()
    agent_demos = [
        {"user": "Mera order ORD-1001 kahan pohancha hai?", **agent.handle_message("Mera order ORD-1001 kahan pohancha hai?")},
        {"user": "ORD-1003 ko shaam ke liye reschedule kar dein", **agent.handle_message("ORD-1003 ko shaam ke liye reschedule kar dein")},
        {"user": "ORD-1001 ka COD confirm hai", **agent.handle_message("ORD-1001 ka COD confirm hai")},
        {"user": "ORD-9999 ka status kya hai?", **agent.handle_message("ORD-9999 ka status kya hai?")},
    ]

    copilot = OperationsCopilot()
    copilot_demos = [
        {"question": "Aaj DHA hub mein late deliveries kyun barh gayi?", **copilot.answer_query("Aaj DHA hub mein late deliveries kyun barh gayi?")},
        {"question": "COD refusal rate kaisa hai?", **copilot.answer_query("COD refusal rate kaisa hai?")},
    ]
    daily_brief = copilot.generate_daily_summary()

    payload = {
        "digital_twin_validation": validation,
        "policy_benchmark_10d": sim_res["summary"],
        "rl_repositioning": rl_res,
        "urdulish_agent_demos": agent_demos,
        "ops_copilot_demos": copilot_demos,
        "daily_ops_brief": daily_brief,
    }
    (metrics_dir / "day4_sim_rl.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")

    pol_rows = "\n".join(
        f"| {r['policy']} | {r['mean_on_time_pct']}% | {r['mean_delivery_min']} | {r['mean_km_per_order']} | {r['mean_utilisation_pct']}% | {r['mean_cost_per_order_pkr']} |"
        for r in sim_res["summary"]
    )
    rl_rows = "\n".join(
        f"| {r['policy']} | {r['mean_episode_reward']} | {r['mean_orders_served']} | {r['mean_unmet_orders']} | {r['mean_deadhead_km']} |"
        for r in rl_res["comparison"]
    )

    report_md = f"""# RaftarExpress — Day 4 Digital Twin, RL Repositioning & AI Agents Report

## 1. Digital Twin Validation (Simulated Greedy vs 60-Day Historical Data)
- **Historical Mean Delivery Time**: `{validation.get('historical_mean_delivery_min')} min`
- **Simulated Greedy Mean Delivery Time**: `{validation.get('simulated_greedy_mean_min')} min`
- **Calibration Delta**: `{validation.get('calibration_diff_min')} min`

## 2. 10-Day Dispatch Policy Benchmark (Same 10 Simulated Days)
| Policy | On-Time % | Mean Time (min) | km / Order | Rider Util % | Cost / Order (PKR) |
| :--- | :---: | :---: | :---: | :---: | :---: |
{pol_rows}

## 3. Gymnasium RL Repositioning (PPO vs Baselines)
- **State**: 26-dim `[hub_demand_12, hub_riders_12, sin(hour), cos(hour)]`
- **Action**: Discrete(13) — Hold or reposition 2 riders from highest-surplus hub
- **Reward**: `+1.0 * served - 0.55 * unmet_backlog - 0.08 * deadhead_km`

| Policy | Mean Reward | Orders Served | Unmet Backlog | Deadhead km |
| :--- | :---: | :---: | :---: | :---: |
{rl_rows}

- **Where RL Helped**: {rl_res['honest_assessment']['where_rl_helped']}
- **Where RL Did Not Help**: {rl_res['honest_assessment']['where_rl_did_not_help']}

## 4. Automatic Daily Operations Summary
{daily_brief}
"""
    (settings.reports_dir / "DAY4_SIM_RL_REPORT.md").write_text(report_md, encoding="utf-8")
    logger.info("Day 4 complete. Report saved to reports/DAY4_SIM_RL_REPORT.md")
    return payload


if __name__ == "__main__":
    run_all_day4()
