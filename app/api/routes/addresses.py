"""Address Intelligence API endpoints."""

from fastapi import APIRouter, Depends

from app.address_intelligence.confidence import (
    AddressIntelligencePipeline,
    AddressResolutionResult,
)
from app.address_intelligence.normalizer import normalize_address
from app.address_intelligence.parser import ParsedAddress
from app.api.dependencies import get_address_pipeline
from app.api.schemas import (
    AddressRequest,
    EvaluateAddressesRequest,
    NormalizeResponse,
)

router = APIRouter(prefix="/addresses", tags=["Address Intelligence"])


@router.post("/normalise", response_model=NormalizeResponse)
def normalise_address_endpoint(payload: AddressRequest) -> NormalizeResponse:
    """Normalize a Pakistani address while preserving Urdu/Roman Urdu tokens."""
    res = normalize_address(payload.address)
    return NormalizeResponse(**res.__dict__)


@router.post("/parse", response_model=ParsedAddress)
def parse_address_endpoint(
    payload: AddressRequest,
    pipeline: AddressIntelligencePipeline = Depends(get_address_pipeline),
) -> ParsedAddress:
    """Parse a Pakistani address into structured Pydantic components."""
    norm = normalize_address(payload.address)
    return pipeline.parser.parse(norm.normalized)


@router.post("/geocode", response_model=AddressResolutionResult)
def geocode_address_endpoint(
    payload: AddressRequest,
    pipeline: AddressIntelligencePipeline = Depends(get_address_pipeline),
) -> AddressResolutionResult:
    """Normalize, parse, match landmarks, geocode, and score an address."""
    return pipeline.resolve(payload.address)


@router.post("/evaluate", response_model=list[AddressResolutionResult])
def evaluate_addresses_endpoint(
    payload: EvaluateAddressesRequest,
    pipeline: AddressIntelligencePipeline = Depends(get_address_pipeline),
) -> list[AddressResolutionResult]:
    """Batch-evaluate a list of Pakistani addresses."""
    return [pipeline.resolve(addr) for addr in payload.addresses]
