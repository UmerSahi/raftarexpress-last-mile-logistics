"""Real-time GPS tracking, Redis/in-memory state, Kafka-style streaming, dispatch, and impact evaluation."""

from app.realtime.dispatcher import RealtimeDispatcher, run_realtime_load_test
from app.realtime.impact import compute_platform_impact
from app.realtime.state_store import (
    KAFKA_TOPICS,
    OrderLiveState,
    RealtimeStateStore,
    RiderLiveState,
    get_state_store,
)

__all__ = [
    "KAFKA_TOPICS",
    "OrderLiveState",
    "RealtimeDispatcher",
    "RealtimeStateStore",
    "RiderLiveState",
    "compute_platform_impact",
    "get_state_store",
    "run_realtime_load_test",
]
