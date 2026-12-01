# RaftarExpress AI Last-Mile Logistics Platform — Implementation Plan

## 1. Executive Summary
This document outlines the phased engineering plan for building the **RaftarExpress** AI Last-Mile Logistics Platform for Lahore, Punjab, Pakistan (25,000 daily orders, 800 riders, 60-day historical window = 1,500,000 orders).

## 2. Environment Assessment & Technical Risks
| Dimension | Observed State | Risk / Constraint | Mitigation Strategy |
| :--- | :--- | :--- | :--- |
| **OS & Python** | Windows, Python 3.12.5 | None | Standardize on Python 3.12+ type hints and `pydantic-settings`. |
| **PostgreSQL** | PostgreSQL 17.0 running locally | PostGIS extension availability to be verified | Check `postgis` extension in local PG17; provide `docker-compose.yml` with `postgis/postgis:16-3.4` for containerized deployments. |
| **Docker** | Not installed on host | Cannot run local OSRM Docker container directly on this host | Deliver complete `docker-compose.yml` + OSRM setup scripts; implement `RoutingEngine` with `OSRMBackend`, `NetworkXRoutingBackend` (real Lahore OSM road graph), and `ValhallaBackend` interface so routing executes accurately locally and seamlessly switches to OSRM when Docker is available. |
| **Disk Space** | ~2.13 GB free on C: | 1.5M orders + OSM extracts + Postgres tables could exceed free space if stored redundantly | Stream batch generation directly to PostgreSQL or compressed Parquet; keep dev sample lightweight; document full 1.5M production execution. |
| **Memory & CPU** | 8 GB RAM, 12 logical cores | Loading 1.5M rows into Pandas at once risks OOM | Use chunked/batched NumPy generation (`batch_size=25_000`), SQL `COPY`/bulk insert, and SQL-side aggregations for analytics. |
| **External APIs** | Nominatim (1 req/s limit), optional LLM API | Rate limits and offline test reliability | Strict rate limiter + SQLite/JSON disk cache for Nominatim; deterministic rule-based parser fallback when LLM API key is absent; mocked external calls in `pytest`. |

## 3. Execution Order & Phases
1. **Phase 0: Engineering Plan & Repository Foundation** (`config.py`, `logging.py`, `exceptions.py`, `pyproject.toml`, `requirements.txt`, `.env.example`, `.gitignore`, `Makefile`, `Dockerfile`, `docker-compose.yml`).
2. **Phase 1: Database Schema & Migrations** (SQLAlchemy 2.0 + GeoAlchemy2 models for all 11 tables, Alembic setup, `db_healthcheck.py`, SQL operational query examples).
3. **Phase 2: Lahore Road Network & Routing Engine** (`osm_extractor.py`, `road_network.py`, `routing_engine.py`, `OSRMBackend`, `NetworkXRoutingBackend`, `ValhallaBackend`, straight-line vs road-distance comparative analysis on >=500 OD pairs).
4. **Phase 3: H3 Spatial Indexing & Heatmaps** (`h3_indexer.py`, resolution justification comparing Res 7, 8, 9, spatial aggregation, interactive Folium HTML heatmaps with time filters).
5. **Phase 4: Address Intelligence Pipeline** (`normalizer.py`, `parser.py`, `landmark_matcher.py`, `geocoder.py`, `confidence.py`, 200-address synthetic labelled evaluation benchmark).
6. **Phase 5: Synthetic Logistics Data Generator** (`generator.py`, `demand_model.py`, `traffic_model.py`, `rider_model.py`, `cod_model.py`) supporting both `dev` mode and `prod` (1.5M orders / 60 days / 800 riders) mode with reproducible seeds.
7. **Phase 6: Database Loading & Validation** (`load_database.py` using batched `COPY`/bulk inserts, relational & spatial integrity checks).
8. **Phase 7: Geospatial EDA** (`demand_analysis.py`, `delivery_analysis.py`, `rider_analysis.py`, `hotspot_analysis.py`, `run_eda.py`) producing HTML maps, Plotly/Matplotlib/Seaborn figures, and written business insights.
9. **Phase 8: FastAPI Service** (`app/api/`) exposing `/health`, `/routing/*`, `/addresses/*`, `/analytics/*`.
10. **Phase 9: Streamlit Operational Dashboard** (`dashboard/app.py`) consuming live database/analytics data across all 10 required sections.
11. **Phase 10: Testing & Quality Gates** (`pytest` unit/integration/e2e suites, `ruff`, `mypy`).
12. **Phase 11: Documentation & GitHub Readiness** (`README.md`, Mermaid diagrams, `git init` and clean commit).

## 4. Verification Policy
Every phase is verified by actual execution and inspection of outputs. We explicitly distinguish between:
- **Implemented & Executed**: Code ran end-to-end against real/local data and outputs were verified.
- **Tested (Mocked/Unit)**: Verified via `pytest` with mocked external services (OSRM/Nominatim/LLM).
- **Blocked by Host Environment**: e.g., Docker daemon not present on host (container configs provided and validated structurally).
