# RaftarExpress Geospatial EDA — Operational Insights

## 1. Demand & Temporal Patterns
- **Total Orders Analysed**: 1,635,625
- **Peak Hour (PKT)**: 19:00
- **Highest-Volume Hub**: Gulberg III Hub (212,788 orders)
- **Insight**: Demand exhibits sharp lunch (11:30–14:30) and dinner (18:30–22:30) surges, with Gulberg III, DHA Phase 5, and Johar Town generating the largest share of volume.

## 2. Delivery Performance
- **Mean Duration**: 16.08 min | **Median**: 15.11 min | **P90**: 24.9 min
- **Overall Late Delivery Rate**: 9.77%
- **Insight**: Inner-city congested hubs (Walled City, Shadman, Gulberg) show elevated P90 tail durations due to arterial bottlenecks.

## 3. COD Refusal Behaviour
- **Overall COD Refusal Rate**: 4.55%
- **Insight**: Refusals rise sharply for delayed deliveries, high-ticket COD orders (>5,000 PKR), and `impatient`/`price_sensitive` segments during late evening hours.

## 4. Rider Utilisation & Supply-Demand
- **Mean Rider Utilisation**: 93.62% (Active delivery hours / 8h shift)
- **Mean Deliveries per Rider**: 2044.53 (34.08 per shift)
- **Eligible H3 Hotspot Cells (n >= 30)**: 785
- **Insight**: Rebalancing idle afternoon riders toward understaffed evening H3 cells can reduce peak-hour late deliveries without expanding total fleet headcount.
