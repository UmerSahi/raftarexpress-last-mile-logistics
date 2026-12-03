"""AI Agents API routes: UrduLish Delivery Agent and Operations Copilot."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.agents.ops_copilot import OperationsCopilot
from app.agents.urdulish_agent import UrduLishDeliveryAgent

router = APIRouter(prefix="/agents", tags=["AI Agents"])

_delivery_agent = UrduLishDeliveryAgent()
_ops_copilot = OperationsCopilot()


class AgentMessageRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=500)


@router.post("/customer")
def customer_delivery_agent(payload: AgentMessageRequest) -> dict:
    """Interact with the grounded UrduLish Customer Delivery Agent."""
    return _delivery_agent.handle_message(payload.message)


@router.post("/copilot")
def operations_copilot(payload: AgentMessageRequest) -> dict:
    """Ask the Operations Copilot a question grounded in real platform metrics."""
    return _ops_copilot.answer_query(payload.message)


@router.get("/daily-summary")
def daily_ops_summary() -> dict[str, str]:
    """Return the automatic daily operations summary."""
    return {"summary": _ops_copilot.generate_daily_summary()}
