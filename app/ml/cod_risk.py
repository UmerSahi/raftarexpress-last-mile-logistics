"""Task 4: COD Failed-Delivery Risk Classifier (No Simulator Segment Leakage, Calibrated Action Tiers)."""

from __future__ import annotations

from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd
import shap
from sklearn.metrics import average_precision_score, roc_auc_score

# Strictly observable order/geo/operational features (NO simulator `customer_segment` label)
COD_FEATURES = [
    "order_value_pkr",
    "estimated_duration_min",
    "road_distance_km",
    "hour",
    "day_of_week",
    "is_weekend",
    "is_rain",
    "is_ramadan",
    "is_high_value",
    "rider_hist_util",
    "hub_code",
    "h3_hist_refusal_rate",
]


def recommend_cod_action(risk_prob: float) -> dict[str, str]:
    """Map calibrated COD refusal probability to actionable operational tiers."""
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
    return {
        "risk_tier": "Low",
        "action": "Standard COD dispatch",
    }


def train_and_evaluate_cod_risk(df: pd.DataFrame) -> dict[str, Any]:
    """Train leak-free LightGBM COD risk classifier, compute PR-AUC, Recall@Top10%, and SHAP."""
    cod = df[df["payment_method"] == "COD"].sort_values("order_timestamp").reset_index(drop=True)
    cod["order_value_pkr"] = cod["order_value_pkr"].astype(float)

    split_idx = int(len(cod) * 0.80)
    train_df = cod.iloc[:split_idx].copy()
    test_df = cod.iloc[split_idx:].copy()

    # Smoothed hub-level historical refusal rate computed strictly on training split (avoids sparse H3 overfit)
    global_ref_rate = float(train_df["cod_refused"].mean())
    hub_stats = train_df.groupby("hub_id")["cod_refused"].agg(["sum", "count"])
    m_smooth = 50.0
    hub_ref = {
        h: float((row["sum"] + m_smooth * global_ref_rate) / (row["count"] + m_smooth))
        for h, row in hub_stats.iterrows()
    }
    for split in (train_df, test_df):
        split["h3_hist_refusal_rate"] = [
            hub_ref.get(h, global_ref_rate) for h in split["hub_id"]
        ]

    X_train = train_df[COD_FEATURES]
    y_train = train_df["cod_refused"].astype(int).to_numpy()
    X_test = test_df[COD_FEATURES]
    y_test = test_df["cod_refused"].astype(int).to_numpy()

    pos_count = max(int(np.sum(y_train == 1)), 1)
    neg_count = int(np.sum(y_train == 0))
    scale_pos_weight = round(neg_count / pos_count, 2)

    clf = lgb.LGBMClassifier(
        n_estimators=200,
        learning_rate=0.05,
        num_leaves=31,
        scale_pos_weight=scale_pos_weight,
        random_state=42,
        verbose=-1,
    )
    clf.fit(X_train, y_train)
    raw_probs = np.asarray(clf.predict_proba(X_test), dtype=float)[:, 1]

    prior_odds = pos_count / max(neg_count, 1)
    raw_odds = np.clip(raw_probs, 1e-6, 1 - 1e-6) / (1.0 - np.clip(raw_probs, 1e-6, 1 - 1e-6))
    adj_odds = raw_odds * prior_odds
    probs = adj_odds / (1.0 + adj_odds)

    pr_auc = round(float(average_precision_score(y_test, probs)), 4)
    roc_auc = round(float(roc_auc_score(y_test, probs)), 4)

    top_k = max(1, int(0.10 * len(probs)))
    top_idx = np.argsort(probs)[::-1][:top_k]
    recall_top_10 = round(float(np.sum(y_test[top_idx]) / max(int(np.sum(y_test)), 1)), 4)

    shap_sample = X_test.iloc[: min(1000, len(X_test))]
    explainer = shap.TreeExplainer(clf)
    shap_vals = explainer.shap_values(shap_sample)
    if isinstance(shap_vals, list):
        shap_vals = shap_vals[1]
    mean_abs_shap = np.mean(np.abs(shap_vals), axis=0)
    top_shap = sorted(
        [
            {"feature": feat, "mean_abs_shap": round(float(val), 4)}
            for feat, val in zip(COD_FEATURES, mean_abs_shap, strict=False)
        ],
        key=lambda x: float(x["mean_abs_shap"]),  # type: ignore[arg-type]
        reverse=True,
    )[:8]

    tier_counts: dict[str, int] = {"Low": 0, "Medium": 0, "High": 0, "Critical": 0}
    for p in probs:
        tier = recommend_cod_action(float(p))["risk_tier"]
        tier_counts[tier] += 1

    return {
        "train_cod_orders": int(len(train_df)),
        "test_cod_orders": int(len(test_df)),
        "positive_rate_pct": round(float(100.0 * np.mean(y_test)), 2),
        "scale_pos_weight": scale_pos_weight,
        "pr_auc": pr_auc,
        "roc_auc": roc_auc,
        "recall_at_top_10_pct": recall_top_10,
        "top_shap_features": top_shap,
        "risk_tier_distribution": tier_counts,
    }
