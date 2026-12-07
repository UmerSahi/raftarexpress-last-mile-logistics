# RaftarExpress — AI Last-Mile Logistics & Geospatial Intelligence Platform

[![CI](https://github.com/UmerSahi/raftarexpress-last-mile-logistics/actions/workflows/ci.yml/badge.svg)](https://github.com/UmerSahi/raftarexpress-last-mile-logistics/actions/workflows/ci.yml)

**Live Deployment (Render + Supabase PostGIS)**: [Operations Console](https://raftarexpress-last-mile-logistics.onrender.com/) · [Swagger API Docs](https://raftarexpress-last-mile-logistics.onrender.com/docs)

A production-grade geospatial, address-intelligence, ML forecasting, VRP optimization, Digital Twin simulation, and AI agent platform built for **RaftarExpress** (Lahore, Punjab, Pakistan: 25,000 daily orders, 800 riders, 60-day historical window).

---

## 1. Business Problem
RaftarExpress faces seven core last-mile operational challenges in Lahore:
1. Inefficient delivery routes and canal/arterial detour penalties.
2. Inaccurate ETAs due to straight-line distance assumptions and time-varying congestion.
3. Informal, landmark-dependent, and Roman-Urdu Pakistani addresses.
4. Spatial demand skew across 12 Lahore fulfillment hubs.
5. Rider supply-demand imbalances during lunch (11:30–14:30), dinner (18:30–22:30), and Ramadan Iftar surges.
6. High COD refusal rates driven by order value, delays, and behavioural segments.
7. Limited operational visibility across Lahore micro-zones.

---

## 2. System Architecture

```mermaid
flowchart TB
    OSM["OpenStreetMap (Lahore)"] --> GEO["Geospatial Engine\n(OSMnx, NetworkX, H3, RoutingEngine)"]
    OSRM["OSRM Docker Service\n(Route & Table API)"] <--> GEO
    NOM["Nominatim Geocoder\n(Rate-Limited + Cached)"] <--> ADDR["Address Intelligence\n(Normalizer, Parser, RapidFuzz, Scorer)"]
    LLM["LLM Provider\n(+ Deterministic Fallback)"] <--> ADDR

    GEO --> PG["PostgreSQL + PostGIS\n(SRID 4326, GiST & B-Tree)"]
    ADDR --> PG
    GEN["Synthetic Data Engine\n(60d / 1.5M Scale)"] --> PG

    PG --> EDA["Geospatial EDA\n(Folium, Plotly, Matplotlib)"]
    PG --> API["FastAPI Service"]
    PG --> DASH["Streamlit Dashboard"]
```

## 3. Database Entity-Relationship Diagram

```mermaid
erDiagram
    HUBS ||--o{ RIDERS : assigns
    HUBS ||--o{ ORDERS : fulfills
    RIDERS ||--o{ ORDERS : carries
    ORDERS ||--|| DELIVERIES : executes
    H3_CELLS ||--o{ ORDERS : indexes
    H3_CELLS ||--o{ TRAFFIC_OBSERVATIONS : observes

    HUBS {
        string hub_id PK
        string hub_name
        geometry location
        string h3_index
    }
    RIDERS {
        string rider_id PK
        string hub_id FK
        string vehicle_type
        string shift_name
        string h3_index
    }
    ORDERS {
        string order_id PK
        datetime order_timestamp
        string payment_method
        numeric order_value_pkr
        geometry destination
        string h3_index
    }
    DELIVERIES {
        string delivery_id PK
        string order_id FK
        float estimated_duration_min
        float actual_duration_min
        float road_distance_km
        boolean cod_refused
    }
```

---

## 4. Technology Stack
- **Core & Geospatial**: Python 3.12, Pandas, NumPy, GeoPandas, Shapely, PyProj (`EPSG:32643`), OSMnx, NetworkX, H3
- **Routing**: Dockerized OSRM (`Route` & `Table` APIs) + `NetworkXRoutingBackend` fallback + `ValhallaBackend` interface
- **Address Intelligence**: RapidFuzz, Nominatim (rate-limited & cached), Pydantic, configurable LLM parser + deterministic fallback
- **Database**: PostgreSQL 17, PostGIS (`SRID 4326`), SQLAlchemy 2.0, GeoAlchemy2, Alembic
- **Serving & Visualization**: FastAPI, Streamlit, Folium, Plotly, Matplotlib, Seaborn
- **Quality**: Pytest, Ruff, MyPy

---

## 5. Quickstart & Execution Pipeline

### 5.1 Environment Setup
```bash
cp .env.example .env
pip install -r requirements.txt
```

### 5.2 Docker Infrastructure (PostgreSQL/PostGIS + OSRM)
```bash
docker compose up -d postgres
bash scripts/setup_osrm.sh
docker compose --profile osrm up -d osrm
alembic upgrade head
python -m scripts.db_healthcheck
```

### 5.3 Run Core Pipelines
```bash
# 1. Extract Lahore OSM road network, landmarks & Straight-Line vs Road-Distance analysis
python -m scripts.build_network

# 2. Run 200-address synthetic evaluation benchmark
python -m scripts.run_address_evaluation

# 3. Generate synthetic logistics data (use --mode production for 1.5M orders)
python -m scripts.generate_data --mode representative
# Full 1.5M scale:
# python -m scripts.generate_data --mode production

# 4. Load into PostgreSQL/PostGIS
python -m scripts.load_database

# 5. Run Geospatial EDA & generate H3 heatmaps
python -m scripts.run_eda

# 6. Days 2–5: ML Models, OR-Tools VRP, Digital Twin/RL, & Capstone Load Test + Impact
python -m scripts.run_day2_models
python -m scripts.run_day3_vrp
python -m scripts.run_day4_sim_rl
python -m scripts.run_day5_capstone
```

### 5.4 Full Docker Stack (PostGIS + Redis + Redpanda/Kafka + OSRM + Prometheus)
```bash
docker compose up -d postgres redis api dashboard
# Optional profiles for local OSRM, Kafka streaming & Prometheus monitoring:
docker compose --profile osrm --profile streaming --profile monitoring up -d
```

### 5.4 Start API & Dashboard
```bash
uvicorn app.api.main:app --host 0.0.0.0 --port 8000 --reload
streamlit run dashboard/app.py
```

### 5.5 Example API Requests
```bash
curl http://localhost:8000/health
curl "http://localhost:8000/routing/route?orig_lat=31.5112&orig_lon=74.3425&dest_lat=31.4697&dest_lon=74.4090"
curl -X POST http://localhost:8000/addresses/geocode -H "Content-Type: application/json" -d '{"address":"House 24, Street 8, DHA Phase 6, Lahore"}'
```

### 5.6 Testing & Linting
```bash
pytest
ruff check app scripts tests dashboard
mypy app scripts
```

---

## 6. Operations Console Screenshots

### 1. Dispatch Overview (60-Day KPIs, Peak Curves, Area SLA & Hub Board)
![Dispatch Overview](docs/screenshots/01_dispatch_overview.jpg)

### 2. H3 Spatial Maps (Res 8 Heatmaps & Priority Hotspots)
![H3 Spatial Maps](docs/screenshots/02_h3_spatial_maps.jpg)

### 3. Route Engine (Live Lahore Road Routing)
![Route Engine](docs/screenshots/03_route_engine.jpg)

### 4. Address Intelligence (Pakistani Parser, Geocoder & 200-Address Benchmark)
![Address Intelligence](docs/screenshots/04_address_intelligence.png)

### 5. ML & Forecasting — Day 2 (ETA, Quantile Calibration, 24h WAPE, COD SHAP & Prep-Time)
![ML & Forecasting](docs/screenshots/05_ml_forecasting_day2.png)

---

## 7. Documentation Index
- [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md)
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- [docs/MODEL_CARDS.md](docs/MODEL_CARDS.md)
- [docs/VRP_FORMULATION.md](docs/VRP_FORMULATION.md)
- [docs/API_AND_USER_GUIDES.md](docs/API_AND_USER_GUIDES.md)
- [docs/DEMO_AND_SLIDE_DECK.md](docs/DEMO_AND_SLIDE_DECK.md)
- [docs/RaftarExpress_CEO_Capstone_Deck.pptx](docs/RaftarExpress_CEO_Capstone_Deck.pptx) (12-slide Executive PowerPoint Deck)
- [DATA_DICTIONARY.md](DATA_DICTIONARY.md)
- [ASSUMPTIONS.md](ASSUMPTIONS.md)
- [reports/EDA_INSIGHTS.md](reports/EDA_INSIGHTS.md)
- [reports/DAY2_EVALUATION_REPORT.md](reports/DAY2_EVALUATION_REPORT.md)
- [reports/DAY3_VRP_REPORT.md](reports/DAY3_VRP_REPORT.md)
- [reports/DAY4_SIM_RL_REPORT.md](reports/DAY4_SIM_RL_REPORT.md)
- [reports/DAY5_CAPSTONE_REPORT.md](reports/DAY5_CAPSTONE_REPORT.md)
