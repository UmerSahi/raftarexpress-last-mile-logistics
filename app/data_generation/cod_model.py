"""Probabilistic COD refusal model based on order value, delay, segment, hour, and area.

Assumptions:
- Prepaid orders have 0% COD refusal.
- COD refusal probability is modelled via a logistic function (not a flat constant).
- Drivers: high order value (>5000 PKR), delivery delay past ETA, late-night hours,
  behavioural segment (`impatient`, `price_sensitive`), and bounded area-level variation.
"""

from __future__ import annotations

import numpy as np

SEGMENT_LOGIT_OFFSETS = {
    "reliable": -0.85,
    "new_user": 0.15,
    "price_sensitive": 0.45,
    "impatient": 0.60,
}


def simulate_cod_refusals(
    payment_methods: np.ndarray,
    order_values_pkr: np.ndarray,
    delay_minutes: np.ndarray,
    hours: np.ndarray,
    customer_segments: np.ndarray,
    area_risk_offsets: np.ndarray,
    rng: np.random.Generator,
) -> np.ndarray:
    """Return boolean array indicating COD refusal for each order."""
    n = len(payment_methods)
    refused = np.zeros(n, dtype=bool)
    cod_mask = payment_methods == "COD"
    if not np.any(cod_mask):
        return refused

    norm_val = np.clip((order_values_pkr[cod_mask] - 2500.0) / 3000.0, -1.0, 2.5)
    pos_delay = np.clip(delay_minutes[cod_mask] / 15.0, 0.0, 3.0)
    late_night = ((hours[cod_mask] >= 22) | (hours[cod_mask] <= 5)).astype(np.float64) * 0.45
    seg_offset = np.array([SEGMENT_LOGIT_OFFSETS.get(str(s), 0.0) for s in customer_segments[cod_mask]])

    logits = (
        -3.15
        + 0.42 * norm_val
        + 0.55 * pos_delay
        + late_night
        + seg_offset
        + area_risk_offsets[cod_mask]
    )
    probs = 1.0 / (1.0 + np.exp(-logits))
    refused[cod_mask] = rng.random(size=int(np.sum(cod_mask))) < probs
    return refused
