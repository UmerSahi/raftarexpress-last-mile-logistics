# RaftarExpress Engineering & Modelling Assumptions

## 1. Geographic Scope (Lahore, Pakistan)
- **Bounding Box**: Approximately `31.35°N–31.65°N`, `74.15°E–74.50°E` covering Lahore's urban and peri-urban core (DHA Phases 1–8, Gulberg, Model Town, Johar Town, Bahria Town, Walled City / Data Ganj Bakhsh, Cantt, Iqbal Town, Shadman, Township, Shahdara).
- **Metric CRS**: `EPSG:32643` (WGS 84 / UTM Zone 43N) for road lengths, buffer checks, and positional error calculations.
- **Storage CRS**: `EPSG:4326` (WGS 84) in PostgreSQL/PostGIS.

## 2. Routing & Travel Time Assumptions
- **OSRM Car Profile Limitation**: Standard OSRM uses a `car` routing profile. Motorcycles in Lahore navigate narrow *gallis* (alleys), filter through congestion, and make U-turns more flexibly than cars, while also facing speed-breaker and weather constraints. Therefore, OSRM car travel times are treated as a **baseline road-network estimate**, not exact rider travel times. The `RoutingBackend` abstraction allows plugging in a motorcycle-tuned `ValhallaBackend` or custom OSRM Lua profile later.
- **NetworkX Fallback**: When Docker/OSRM is unavailable on the host, `NetworkXRoutingBackend` computes shortest-path routes over the extracted OSMnx Lahore drivable network using road-class-specific speeds (`motorway`: 80 km/h, `trunk`: 60 km/h, `primary`: 45 km/h, `secondary`: 35 km/h, `tertiary`: 28 km/h, `residential`: 20 km/h, `service`: 15 km/h).

## 3. Synthetic Data Generation Assumptions (60 Days, 1.5M Orders, 800 Riders)
- **Hubs**: 12 strategic Lahore fulfillment hubs placed in major commercial/residential clusters (DHA, Gulberg, Johar Town, Model Town, Bahria Town, Cantt, Iqbal Town, Walled City, Shahdara, Township, Cavalry Ground, Sabzazar).
- **Temporal Demand**:
  - **Morning**: 08:00–11:30 (moderate baseline).
  - **Lunch Peak**: 11:30–14:30 (~1.45x baseline).
  - **Afternoon Lull**: 14:30–18:30 (~0.90x baseline).
  - **Dinner Peak**: 18:30–22:30 (~1.75x baseline).
  - **Late Night**: 22:30–08:00 (low baseline).
  - **Weekends (Sat/Sun)**: +12% evening volume, shifted slightly later.
- **Configurable Ramadan Window**: Default scenario includes a configurable 15-day Ramadan overlap (e.g., Days 45–59 of the 60-day window) with:
  - Reduced daytime food/retail demand (09:00–16:00: 0.65x).
  - **Iftar Surge** (17:00–19:30: 2.3x).
  - **Suhoor Demand** (02:30–04:30: 1.4x).
  - Shifted rider evening/night availability.
- **Weather (Rain)**: ~10% of days experience light or heavy rain windows, reducing rider speed by 20–35%, increasing delivery duration by 25–45%, and increasing cancellation/failure probabilities.
- **Promotional / Sale Days**: Configurable flash sales (+35% demand), weekend promos (+20%), and a mega-sale event (+60%).

## 4. COD Refusal Probabilistic Model
COD accounts for ~78% of Pakistani e-commerce/last-mile orders. Refusal is modelled via a logistic probability function rather than a flat rate:
$$P(\text{refusal}) = \sigma(\beta_0 + \beta_{\text{val}} \cdot \text{norm\_value} + \beta_{\text{delay}} \cdot \text{delay\_min} + \beta_{\text{seg}} + \beta_{\text{hour}} + \beta_{\text{area}})$$
- Higher order values (>5,000 PKR), late deliveries (>20 min past ETA), late-night hours, and `impatient`/`price_sensitive` synthetic segments increase refusal odds, while `reliable` and `PREPAID` orders have 0% COD refusal.
- Area-level variance is bounded so refusals are realistic and distributed across Lahore rather than concentrated in a single cell.

## 5. Address Evaluation Benchmark Disclosure
- The 200-address evaluation dataset is a **synthetic benchmark** anchored to documented OpenStreetMap coordinates in Lahore with controlled spatial offsets (10m–40m for building/street centroids). It does **not** represent real customer addresses or a real-world production accuracy study.
- Confidence scores are heuristic, explainable composite scores in `[0, 1]` and are **not** statistically calibrated probabilities.
