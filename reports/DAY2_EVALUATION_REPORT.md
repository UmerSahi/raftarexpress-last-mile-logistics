# RaftarExpress — Day 2 ML & Forecasting Evaluation Report

## 1. ETA Point Prediction (OSRM Baseline vs ML)
Evaluated on temporal 20% holdout (`35,233` deliveries):

| Model | MAE (min) | RMSE (min) | Within ±5 min |
| :--- | :---: | :---: | :---: |
| OSRM Baseline | 19.439 | 21.128 | 0.74% |
| Linear Regression | 3.583 | 5.17 | 77.43% |
| LightGBM | 3.052 | 4.339 | 83.93% |
| XGBoost | 3.058 | 4.327 | 83.68% |

## 2. ETA Confidence Intervals (Quantile Regression P10 / P50 / P90)
- **Empirical `<= P10`**: `10.13%` (target: 10%)
- **Empirical `<= P50`**: `46.08%` (target: 50%)
- **Empirical `<= P90`**: `83.23%` (target: 90%)
- **80% Interval Coverage (`[P10, P90]`)**: `73.1%` (mean width: `8.25 min`)
- **Sample Customer Range**: `35–40 min` (Actual: `30.7 min`)
- **Live Update Example**: `25–35 min` (Confidence: `High`)

## 3. 24-Hour H3 Hourly Demand Forecasting (WAPE)
Evaluated over the final 7 days (168 hours) across top 80 H3 cells:

| Scenario | Test Rows | Seasonal Naive WAPE | LightGBM WAPE |
| :--- | :---: | :---: | :---: |
| overall | 26,880 | 49.34% | 40.44% |
| ramadan | 26,880 | 49.34% | 40.44% |
| sale_days | 3,840 | 41.93% | 42.12% |
| rain_days | 1,920 | 48.15% | 37.06% |

## 4. COD Failed-Delivery Risk Classifier
- **Test COD Orders**: `28,088` (Positive refusal rate: `4.95%`)
- **Imbalance Handling**: `scale_pos_weight = 21.28`
- **PR-AUC**: `0.0868` | **ROC-AUC**: `0.6545`
- **Recall @ Top 10% Riskiest Orders**: `21.67%`
- **Top SHAP Drivers**: `segment_code` (0.6552), `order_value_pkr` (0.1434), `rider_hist_util` (0.1011), `prep_time_min` (0.0949)
- **Action Policy Distribution**: {'Low': 25303, 'Medium': 2776, 'High': 9, 'Critical': 0}

## 5. Restaurant Prep-Time & Just-in-Time Dispatch Savings
- **Prep-Time MAE**: `2.017 min` (Mean actual prep: `18.76 min`)
- **Naive Dispatch Rider Wait**: `12.24 min/order`
- **ML JIT Dispatch Rider Wait**: `1.57 min/order`
- **Rider Wait Saved**: **`10.67 min/order`** (`87.17%` reduction)
- **Projected Fleet Savings at 25,000 orders/day**: **`4,445.8 rider-hours/day`**
