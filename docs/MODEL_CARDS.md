# RaftarExpress — Model Cards (Days 2–4)

## 1. Conformal Quantile ETA Predictor (`app/ml/eta_model.py`)
- **Task**: Predict total door-to-door delivery duration (minutes) and calibrated customer ETA range (`P10`, `P50`, `P90`).
- **Training Data**: Strictly chronological split across Lahore orders (`37,624` train / `9,406` holdout), using observable pre-dispatch features (road distance, hour of day, rain/Ramadan indicators, merchant historical prep average, stop queue). Zero post-delivery leakage.
- **Measured Performance**:
  - OSRM Drive-Only Baseline: MAE `4.972 min`, RMSE `7.397 min`, Within +-5 min `65.93%`
  - Linear Regression: MAE `3.542 min`, Within +-5 min `78.49%`
  - **LightGBM**: MAE **`3.428 min`**, RMSE **`4.762 min`**, Within +-5 min **`78.64%`**
  - Conformal Calibration: `<= P10 = 5.88%`, `<= P50 = 45.93%`, `<= P90 = 86.35%`, 80% interval empirical coverage **`80.47%`** (mean width `10.18 min`).
- **Fairness & Customer UX**: Customer-facing range is snapped consistently around `[p10, p90]` (e.g., `10–20 min`) so the UI never contradicts `P50`.

## 2. Citywide 24-Hour H3 Demand Forecaster (`app/ml/demand_forecast.py`)
- **Task**: Predict next-day hourly demand across all `112` active Lahore H3 Resolution-8 hexagons (`107,520` train / `51,072` test rows).
- **Measured WAPE Comparison (Seasonal Naive vs LightGBM)**:
  - Overall: `86.84%` -> **`77.26%`**
  - Normal Days: `88.93%` -> **`71.41%`**
  - Ramadan: `87.73%` -> **`79.65%`**
  - Sale Days: `74.89%` -> **`70.0%`**
  - Rain Days: `81.75%` -> **`81.23%`**
- **Limitations**: Extreme unannounced flash sales or sudden monsoon cloudbursts rely on lagging features unless weather/promo alerts are pushed upstream.

## 3. COD Refusal Risk Classifier (`app/ml/cod_risk.py`)
- **Task**: Score Cash-on-Delivery refusal probability at order confirmation using observable signals (`is_ramadan`, `order_value_pkr`, `hour`, `rider_hist_util`, `estimated_duration_min`, `h3_hist_refusal_rate`). Customer segment IDs from simulation are excluded.
- **Measured Metrics (`7,492` test COD orders, `5.17%` positive rate)**:
  - `scale_pos_weight`: `21.23`
  - `PR-AUC`: `0.0584`, `ROC-AUC`: `0.518`, Recall@Top-10%: `10.08%`
  - Actionable Tier Distribution: Low `6,374`, Medium `905`, High `195`, Critical `18`. High/Critical orders route to automated IVR/WhatsApp confirmation rather than blind dispatch.

## 4. Prep-Time Regressor & JIT Dispatch (`app/ml/prep_time.py`)
- **Task**: Estimate vendor preparation duration (`mean actual = 9.99 min`) to dispatch riders Just-In-Time.
- **Measured Performance**: Prep MAE **`2.378 min`**; cuts rider wait at merchant from `3.73 min` (fixed buffer) to `1.47 min` (**`60.59%` reduction**, `941.7 rider-hours/day` saved at 25k orders/day), keeping mean food hold time at `0.95 min`.

## 5. PPO Rider Repositioning Agent (`app/simulation/rl_env.py`)
- **Environment**: `LahoreRepositionEnv` (Gymnasium, `26`-dim state of hub queues/rider deficits/hour, `13`-dim action space, `45` training epochs).
- **Honest Assessment**: PPO (`mean reward 879.87`, `74.6` deadhead km) learns to pre-position idle bikes from residential zones ahead of the 18:00–22:00 dinner peak, while a simple max-deficit heuristic (`979.6` orders served, `629.9` deadhead km) remains competitive on short 24-hour episodes with lower variance.
