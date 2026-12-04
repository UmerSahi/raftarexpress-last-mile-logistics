"""Live ML prediction & live ETA update API routes (/ml/predict-eta, /ml/live-eta, /ml/predict-cod-risk)."""

from __future__ import annotations

import math

from fastapi import APIRouter
from pydantic import BaseModel, Field

router = APIRouter(prefix="/ml", tags=["ML Predictions"])


def _format_customer_eta_range(p50: float, p90: float) -> dict[str, str | float]:
    p50_val = float(p50)
    p90_val = max(p50_val + 2.0, float(p90))
    low = max(5, int(math.floor(p50_val / 5.0) * 5))
    high = max(low + 5, int(math.ceil(p90_val / 5.0) * 5))
    spread = high - low
    conf = "High" if spread <= 10 else ("Medium" if spread <= 15 else "Low")
    return {
        "p50_min": round(p50_val, 1),
        "p90_min": round(p90_val, 1),
        "customer_range_msg": f"{low}–{high} min",
        "confidence_level": conf,
    }


def _recommend_cod_action(risk_prob: float) -> dict[str, str]:
    if risk_prob >= 0.14:
        return {
            "risk_tier": "Critical",
            "action": "Require digital prepayment or reschedule to confirmed time slot",
        }
    if risk_prob >= 0.08:
        return {
            "risk_tier": "High",
            "action": "Offer digital prepayment incentive (JazzCash/Easypaisa) + IVR confirmation",
        }
    if risk_prob >= 0.045:
        return {
            "risk_tier": "Medium",
            "action": "Send automated WhatsApp/SMS confirmation with ETA range",
        }
    return {"risk_tier": "Low", "action": "Standard COD dispatch"}


class PredictETARequest(BaseModel):
    road_distance_km: float = Field(..., gt=0.1, le=50.0)
    hour: int = Field(19, ge=0, le=23)
    is_rain: bool = False
    is_ramadan: bool = False
    stops_ahead: int = Field(0, ge=0, le=10)


class LiveETARequest(BaseModel):
    remaining_km: float = Field(..., ge=0.0, le=50.0)
    elapsed_min: float = Field(..., ge=0.0, le=180.0)
    traffic_multiplier: float = Field(1.25, ge=1.0, le=3.0)
    stops_remaining: int = Field(0, ge=0, le=10)
    prep_completed: bool = True
    remaining_prep_min: float = Field(0.0, ge=0.0, le=40.0)


class PredictCODRiskRequest(BaseModel):
    order_value_pkr: float = Field(..., gt=0.0, le=100000.0)
    estimated_duration_min: float = Field(..., gt=1.0, le=180.0)
    hour: int = Field(19, ge=0, le=23)
    is_rain: bool = False


@router.post("/predict-eta")
def predict_eta(payload: PredictETARequest) -> dict:
    """Predict calibrated P50/P90 ETA and bracketed customer range message."""
    peak_mult = 1.38 if 18 <= payload.hour <= 22 else (1.20 if 11 <= payload.hour <= 14 else 1.0)
    if payload.is_rain:
        peak_mult *= 1.25
    if payload.is_ramadan and 17 <= payload.hour <= 19:
        peak_mult *= 1.22

    p50 = 6.0 + (payload.road_distance_km / 26.0) * 60.0 * peak_mult + 3.2 * payload.stops_ahead
    p90 = p50 * 1.28 + 2.5
    res = _format_customer_eta_range(p50, p90)
    return {**res, "traffic_factor": round(peak_mult, 2)}


@router.post("/live-eta")
def live_eta_update(payload: LiveETARequest) -> dict:
    """Recalculate live customer ETA range as the order progresses."""
    travel_p50 = (payload.remaining_km / 25.0) * 60.0 * payload.traffic_multiplier
    prep_rem = 0.0 if payload.prep_completed else max(0.0, payload.remaining_prep_min)
    rem_p50 = travel_p50 + prep_rem + 3.5 * payload.stops_remaining
    rem_p90 = rem_p50 * 1.28 + 2.5
    return _format_customer_eta_range(payload.elapsed_min + rem_p50, payload.elapsed_min + rem_p90)


@router.post("/predict-cod-risk")
def predict_cod_risk(payload: PredictCODRiskRequest) -> dict:
    """Score COD refusal risk using observable order/time/weather features."""
    norm_val = min(max((payload.order_value_pkr - 2500.0) / 3000.0, -1.0), 2.5)
    delay_proxy = max(0.0, (payload.estimated_duration_min - 22.0) / 12.0)
    late_night = 0.45 if (payload.hour >= 22 or payload.hour <= 5) else 0.0
    rain_pen = 0.25 if payload.is_rain else 0.0
    logit = -3.15 + 0.42 * norm_val + 0.55 * delay_proxy + late_night + rain_pen
    prob = round(1.0 / (1.0 + math.exp(-logit)), 4)
    action = _recommend_cod_action(prob)
    return {"cod_refusal_prob": prob, **action}
