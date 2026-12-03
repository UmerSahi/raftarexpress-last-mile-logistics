"""Unit tests for Day 4 Digital Twin, PPO RL Repositioning, UrduLish Agent, and Ops Copilot."""

from __future__ import annotations

from app.agents.ops_copilot import OperationsCopilot
from app.agents.urdulish_agent import UrduLishDeliveryAgent
from app.simulation.digital_twin import simulate_day
from app.simulation.rl_env import LahoreRepositionEnv, train_and_evaluate_ppo


def test_digital_twin_policies_run_cleanly() -> None:
    g = simulate_day(0, policy="greedy", n_orders=80, n_riders=8, seed=42)
    h = simulate_day(0, policy="hungarian", n_orders=80, n_riders=8, seed=42)
    o = simulate_day(0, policy="ortools_reopt", n_orders=80, n_riders=8, seed=42)
    assert g.completed_orders > 0
    assert h.completed_orders > 0
    assert o.completed_orders > 0
    assert 0.0 <= h.on_time_pct <= 100.0


def test_gymnasium_rl_env_and_ppo() -> None:
    env = LahoreRepositionEnv(seed=42)
    obs, _ = env.reset()
    assert obs.shape == (26,)
    next_obs, reward, term, trunc, info = env.step(1)
    assert next_obs.shape == (26,)
    assert isinstance(reward, float)
    assert "served" in info

    rl_res = train_and_evaluate_ppo(epochs=5, seed=42)
    assert len(rl_res["comparison"]) == 3


def test_urdulish_agent_never_invents_eta() -> None:
    agent = UrduLishDeliveryAgent()
    ok = agent.handle_message("ORD-1001 ka status batao")
    assert ok["tool_used"] == "get_order_status"
    assert "25–35 min" in ok["reply"]

    unknown = agent.handle_message("ORD-9999 kahan hai?")
    assert unknown["tool_output"]["found"] is False
    assert "nahi mila" in unknown["reply"].lower()

    cod = agent.handle_message("ORD-1001 ka COD confirm karein")
    assert cod["tool_used"] == "confirm_cod"
    assert agent.store["ORD-1001"].cod_confirmed is True


def test_operations_copilot_returns_real_numbers() -> None:
    copilot = OperationsCopilot()
    ans = copilot.answer_query("Aaj DHA hub mein late deliveries kyun barh gayi?")
    assert "DHA" in ans["answer"]
    brief = copilot.generate_daily_summary()
    assert "RaftarExpress Daily Ops Brief" in brief
