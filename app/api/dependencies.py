"""FastAPI dependency providers."""

from functools import lru_cache

from app.address_intelligence.confidence import AddressIntelligencePipeline
from app.geospatial.routing_engine import OSRMBackend, RoutingEngine


@lru_cache(maxsize=1)
def get_routing_engine() -> RoutingEngine:
    """Return a cached RoutingEngine (falls back cleanly if road graph not yet built)."""
    try:
        return RoutingEngine()
    except Exception:
        return RoutingEngine(backend=OSRMBackend())


@lru_cache(maxsize=1)
def get_address_pipeline() -> AddressIntelligencePipeline:
    """Return a cached AddressIntelligencePipeline."""
    return AddressIntelligencePipeline()
