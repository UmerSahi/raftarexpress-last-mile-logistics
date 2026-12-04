# RaftarExpress — Day 2 ML & Forecasting Evaluation Report

## 1. ETA Point Prediction (OSRM Baseline vs ML)
Evaluated on temporal 20% holdout (`9,406` deliveries):

| Model | MAE (min) | RMSE (min) | Within ±5 min |
| :--- | :---: | :---: | :---: |
| OSRM Baseline | 4.972 | 7.397 | 65.93% |
| Linear Regression | 3.542 | 5.104 | 78.49% |
| LightGBM | 3.428 | 4.762 | 78.64% |
| XGBoost | 3.433 | 4.766 | 78.69% |

## 2. ETA Confidence Intervals (Quantile Regression P10 / P50 / P90)
- **Empirical `<= P10`**: `5.88%` (target: 10%)
- **Empirical `<= P50`**: `45.93%` (target: 50%)
- **Empirical `<= P90`**: `86.35%` (target: 90%)
- **80% Interval Coverage (`[P10, P90]`)**: `80.47%` (mean width: `10.18 min`)
- **Sample Customer Range**: `10–20 min` (Actual: `5.0 min`)
- **Live Update Example**: `20–30 min` (Confidence: `High`)

## 3. 24-Hour H3 Hourly Demand Forecasting (WAPE)
Evaluated over the final 21 days across all 112 active H3 cells:

| Scenario | Test Rows | Seasonal Naive WAPE | LightGBM WAPE |
| :--- | :---: | :---: | :---: |
| overall | 51,072 | 86.84% | 77.26% |
| normal_days | 8,064 | 88.93% | 71.41% |
| ramadan | 40,320 | 87.73% | 79.65% |
| sale_days | 8,064 | 74.89% | 70.0% |
| rain_days | 2,688 | 81.75% | 81.23% |

## 4. COD Failed-Delivery Risk Classifier
- **Test COD Orders**: `7,492` (Positive refusal rate: `5.17%`)
- **Imbalance Handling**: `scale_pos_weight = 21.23`
- **PR-AUC**: `0.0584` | **ROC-AUC**: `0.518`
- **Recall @ Top 10% Riskiest Orders**: `10.08%`
- **Top SHAP Drivers**: `is_ramadan` (0.2797), `order_value_pkr` (0.2348), `hour` (0.1739), `rider_hist_util` (0.1733)
- **Action Policy Distribution**: {'Low': 6374, 'Medium': 905, 'High': 195, 'Critical': 18}

## 5. Restaurant Prep-Time & Just-in-Time Dispatch Savings
- **Prep-Time MAE**: `2.378 min` (Mean actual prep: `9.99 min`)
- **Fixed-Buffer Baseline Wait**: `3.73 min/order`
- **ML JIT Dispatch Rider Wait**: `1.47 min/order`
- **Rider Wait Saved**: **`2.26 min/order`** (`60.59%` reduction)
- **Projected Fleet Savings at 25,000 orders/day**: **`941.7 rider-hours/day`**
