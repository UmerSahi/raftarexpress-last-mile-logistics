# RaftarExpress — System Architecture & Handover Guide

## 1. End-to-End Platform Architecture

```mermaid
flowchart LR
    C[Customer App / UrduLish Chat] -->|REST / WebSocket| API[FastAPI Core Gateway]
    R[Rider Mobile View 800 Riders] -->|GPS Ping every 10s| WS[/ws/tracking + POST /realtime/ping/]
    OPS[Operations & CEO Console] -->|Live Map / Demo Runner| API

    WS --> BUS[(Kafka Topics / Ring Buffer: gps.pings, dispatch.events, eta.updates, geofence.alerts)]
    API --> REDIS[(Redis State Store / In-Memory Fallback)]
    API --> PG[(Supabase PostGIS 1.63M Orders)]
    API --> OSRM[OSRM / NetworkX 141k Nodes]

    BUS --> DISP[Sub-Second Dispatcher & 150m Geofencing]
    DISP --> ML[Day 2 LightGBM ETA + COD Risk + Demand]
    DISP --> VRP[Day 3 OR-Tools CVRP/VRPTW/PDP + Prayer Breaks]
    DISP --> RL[Day 4 SimPy Digital Twin & PPO RL]
    API --> PROM[Prometheus /metrics Scraping]
```

## 2. Core Subsystems

| Layer | Module | Purpose | Production / Fallback Behaviour |
| :--- | :--- | :--- | :--- |
| **Geospatial & Road Network** | `app/geospatial/` | 141,362 OSM nodes, cKDTree snap, H3 Res-8 | Uses local OSRM HTTP server when online; falls back automatically to prebuilt Lahore GraphML shortest paths. |
| **Pakistani Address Intelligence** | `app/address_intelligence/` | Roman Urdu/English parser, RapidFuzz, Nominatim | Supports optional LLM refinement (`LLM_PROVIDER`), deterministic regex parser, and society/landmark matching without ever guessing ambiguous streets. |
| **ML & Forecasting (Day 2)** | `app/ml/` | Conformal ETA quantiles, H3 demand, COD risk, prep time | Leakage-free out-of-fold conformal calibration guarantees 80% prediction interval coverage (`80.47%` empirical). |
| **OR-Tools Optimization (Day 3)** | `app/optimization/` | CVRP (25 kg), VRPTW (<1 PM), PDP, solver breaks | Enforces 30-min Zuhr/lunch breaks directly via `SetBreakIntervalsOfVehicle` + Cost/SLA/Fairness sweep. |
| **Digital Twin & Agents (Day 4)** | `app/simulation/`, `app/agents/` | SimPy city simulator, PPO RL, UrduLish agent & Copilot | Zero-hallucination UrduLish agent strictly reads tool outputs; Operations Copilot reports real PostgreSQL/JSON metrics. |
| **Real-Time & Monitoring (Day 5)** | `app/realtime/`, `app/api/routes/realtime.py` | WebSockets, Redis/in-memory state, Kafka topics, geofencing | Sub-millisecond p95 dispatch (`0.81 ms`), `146,977 pings/sec` load-tested capacity, Prometheus `/metrics`. |

## 3. Infrastructure Profiles (`docker-compose.yml`)
- **Core Stack**: `postgres` (PostGIS 16-3.4), `redis` (`redis:7-alpine`), `api` (FastAPI), `dashboard` (Streamlit).
- **Streaming Profile** (`--profile streaming`): Redpanda Kafka-compatible broker (`internal://redpanda:9092`).
- **OSRM Profile** (`--profile osrm`): `osrm-routed --algorithm mld /data/pakistan-latest.osrm`.
- **Monitoring Profile** (`--profile monitoring`): Prometheus scraping `http://api:8000/metrics` every 10s.
