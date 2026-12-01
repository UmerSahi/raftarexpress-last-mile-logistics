# Straight-Line vs Road Distance Engineering Analysis (Lahore)

## Summary Metrics (n = 550 OD Pairs)
- **Mean Straight-Line Distance**: 12.999 km
- **Mean Road Network Distance**: 18.885 km
- **Mean Detour Ratio (Road / Straight-Line)**: 1.47
- **Median Detour Ratio**: 1.406
- **90th Percentile Detour Ratio**: 1.817
- **High-Detour Pairs (Ratio > 1.60)**: 132

## Why Straight-Line Distance Fails in Lahore Last-Mile Operations
1. **Barrier & Canal Crossings**: Lahore is bisected by the Bambawali-Ravi-Bedian (BRB) Canal, Lahore Canal, railway corridors, and Ring Road interchanges. Two points 800m apart across the canal often require 2.5–4.0 km of road travel to reach a bridge/underpass.
2. **One-Way & Divided Arterials**: Major corridors (Mall Road, Ferozepur Road, Jail Road, Canal Bank Road) enforce U-turn loops that inflate short-hop distances by 1.5x–2.5x.
3. **ETA & Dispatch Impact**: Dispatching riders using Haversine radius underestimates travel distance by ~47.0% on average and by >60% on high-detour pairs, directly causing inaccurate ETAs and late deliveries.
