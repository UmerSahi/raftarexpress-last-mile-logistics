# RaftarExpress Platform Architecture

## 1. High-Level System Architecture

```mermaid
flowchart TB
    subgraph External["External Data & Services"]
        OSM["OpenStreetMap (Lahore)"]
        OSRM["OSRM Docker Service (Route & Table API)"]
        NOM["Nominatim Geocoder (Rate-Limited)"]
        LLM["LLM Provider (Configurable + Fallback)"]
    end

    subgraph Core["RaftarExpress Core Platform (Python 3.12)"]
        GEO["Geospatial Engine\n(OSMnx, NetworkX, H3, RoutingEngine)"]
        ADDR["Address Intelligence\n(Normalizer, Parser, RapidFuzz, Geocoder, Scorer)"]
        GEN["Synthetic Data Engine\n(Demand, Traffic, Rider, COD Models)"]
        EDA["Geospatial Analytics & EDA\n(Hotspots, Utilisation, Supply/Demand)"]
    end

    subgraph Storage["Persistence Layer"]
        PG["PostgreSQL 17 + PostGIS\n(SRID 4326, GiST & B-Tree Indexes)"]
        CACHE["Local Cache\n(GraphML, GeoPackage, JSON/Parquet)"]
    end

    subgraph Interfaces["Serving & Presentation"]
        API["FastAPI Service\n(/health, /routing, /addresses, /analytics)"]
        DASH["Streamlit Operational Dashboard\n(10 Interactive Views)"]
    end

    OSM --> GEO
    OSM --> ADDR
    OSRM <--> GEO
    NOM <--> ADDR
    LLM <--> ADDR

    GEO --> PG
    GEO --> CACHE
    ADDR --> PG
    GEN --> PG
    PG --> EDA
    PG --> API
    PG --> DASH
    GEO --> API
    ADDR --> API
    EDA --> DASH
```

## 2. Module Responsibilities
- **`app/core/`**: Environment-based Pydantic settings (`config.py`), structured JSON/console logging (`logging.py`), and domain exceptions (`exceptions.py`).
- **`app/geospatial/`**:
  - `osm_extractor.py`: Downloads Lahore administrative boundary, drivable road network, and OSM landmarks; cleans disconnected components with documented decisions; exports GraphML & GeoPackage.
  - `road_network.py`: Loads road graph, projects to UTM Zone 43N (`EPSG:32643`) for accurate metric lengths, computes edge travel times.
  - `routing_engine.py`: Strategy pattern with `RoutingBackend` interface (`OSRMBackend`, `NetworkXRoutingBackend`, `ValhallaBackend`), LRU/disk caching, retries, and straight-line vs road-distance comparator.
  - `h3_indexer.py`: H3 hexagonal indexing (Res 7/8/9 comparison, production Res 8), spatial aggregation, and Folium HTML heatmap generation with time filters.
- **`app/address_intelligence/`**:
  - `normalizer.py`: Pakistani address normalization (Roman Urdu, Urdu script preservation, abbreviations, deduplication).
  - `parser.py`: Strict Pydantic schema extraction via configurable LLM provider + deterministic regex/dictionary fallback.
  - `landmark_matcher.py`: RapidFuzz matching against OSM Lahore landmarks with geographic plausibility checks.
  - `geocoder.py`: Abstract `GeocodingProvider` + rate-limited, cached `NominatimProvider` with landmark-assisted fallback.
  - `confidence.py`: Explainable `[0, 1]` confidence scoring formula with `High`, `Medium`, `Low`, `Unresolved` categories.
- **`app/data_generation/`**: Vectorized, batched, seed-reproducible generator for Hubs, Riders (800), Orders (up to 1.5M over 60 days), Deliveries, Traffic, and Operational Events.
- **`app/database/`**: SQLAlchemy 2.0 + GeoAlchemy2 ORM (`SRID 4326`), Alembic migrations, connection pooling, and bulk `COPY` / batch loaders.
- **`app/analytics/`**: SQL/GeoPandas/Plotly/Folium EDA modules with minimum sample-size thresholds for hotspot detection.
- **`app/api/`**: FastAPI routers, Pydantic schemas, dependency injection, and OpenAPI docs.
- **`dashboard/`**: Multi-section Streamlit operational dashboard backed by PostgreSQL queries.

## 3. Key Architectural Decisions
1. **Dual Routing Backend**: `OSRMBackend` (primary for Dockerized production) + `NetworkXRoutingBackend` (local fallback using the exact extracted Lahore OSM graph). Both implement `RoutingBackend`, making a future `ValhallaBackend` (for true motorcycle routing profiles) a drop-in addition.
2. **Projected CRS for Metrics, Geographic CRS for Storage**: All geometries are stored in PostGIS as `EPSG:4326` (`SRID 4326`). Metric distance and road-length calculations use `EPSG:32643` (WGS 84 / UTM Zone 43N, covering Lahore at ~74.35°E).
3. **Batch Streaming for 1.5M Scale**: Orders and deliveries are generated in configurable daily/chunk batches (`batch_size=25_000`) to keep peak RAM under 500 MB.
