# RaftarExpress Geospatial EDA — Operational Insights

## 1. Demand & Temporal Patterns
- **Total Orders Analysed**: 130,850
- **Peak Hour (PKT)**: 19:00
- **Highest-Volume Hub**: Gulberg III Hub (16,933 orders)
- **Insight**: Demand exhibits sharp lunch (11:30–14:30) and dinner (18:30–22:30) surges, with Gulberg III, DHA Phase 5, and Johar Town generating the largest share of volume.

## 2. Delivery Performance
- **Mean Duration**: 16.06 min | **Median**: 15.11 min | **P90**: 24.8 min
- **Overall Late Delivery Rate**: 9.81%
- **Insight**: Inner-city congested hubs (Walled City, Shadman, Gulberg) show elevated P90 tail durations due to arterial bottlenecks.

## 3. COD Refusal Behaviour
- **Overall COD Refusal Rate**: 4.48%
- **Insight**: Refusals rise sharply for delayed deliveries, high-ticket COD orders (>5,000 PKR), and `impatient`/`price_sensitive` segments during late evening hours.

## 4. Rider Utilisation & Supply-Demand
- **Mean Rider Utilisation**: 6.29% (Active delivery hours / 8h shift)
- **Mean Deliveries per Rider**: 163.56 (2.73 per shift)
- **Eligible H3 Hotspot Cells (n >= 30)**: 521
- **Insight**: Rebalancing idle afternoon riders toward understaffed evening H3 cells can reduce peak-hour late deliveries without expanding total fleet headcount.
