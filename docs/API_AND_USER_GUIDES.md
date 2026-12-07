# RaftarExpress — API Documentation, User Guides & Future Enhancements

## 1. REST & WebSocket API Quick Reference
Interactive Swagger UI is automatically served at `/docs` and ReDoc at `/redoc`.

| Method & Endpoint | Description | Example Consumer |
| :--- | :--- | :--- |
| `GET /health` | DB connectivity + routing backend (`osrm` or `networkx`) | Load balancers, CI |
| `GET /metrics` | Prometheus text exposition format metrics (10s scrape) | Prometheus / Grafana |
| `POST /addresses/resolve` | Normalize, parse & geocode Roman Urdu / English Lahore address | Order checkout / Ops |
| `POST /routing/route` | Compute road route & geometry across 141k Lahore OSM nodes | Route Engine / VRP |
| `POST /ml/predict-eta` | Conformal calibrated `P10 / P50 / P90` & customer range | Dispatch / Customer |
| `POST /ml/predict-cod-risk` | Score COD refusal probability + recommended confirmation action | Checkout COD gate |
| `POST /ml/live-eta` | Recalculate live ETA en route from remaining km & traffic | WebSocket ETA push |
| `GET /realtime/state` | Current fleet snapshot across 12 hubs & 800 riders | Live Ops Map |
| `POST /realtime/ping` | Ingest GPS ping, update Redis/store & evaluate 150 m geofence | Rider Mobile App |
| `POST /realtime/dispatch` | Sub-second order assignment + live ETA WebSocket broadcast | Order Service |
| `GET /realtime/rider/{id}` | Rider shift progress, load (kg), active stop & break status | Rider Mobile View |
| `GET /realtime/track/{id}` | Verified order tracking, live ETA range & rider lat/lon | Customer Tracking |
| `WS /ws/tracking` | Real-time push channel for pings, dispatches, ETA & geofences | Live Ops Map |
| `POST /agents/customer` | Tool-grounded UrduLish assistant ("Mera parcel kahan hai?") | Customer Support |
| `POST /agents/copilot` | Operations Copilot grounded in PostgreSQL & evaluation JSONs | Hub Managers |

---

## 2. Persona User Guides

### A. Hub & Operations Manager (Views 1–3, 6, 9)
1. **Monitor Fleet**: Open **View 9 (`9 Live Ops & Apps`)** to observe live riders on the Lahore Leaflet map, active 150 m arrival geofence rings, and real-time WebSocket stream events.
2. **Switch VRPTW Policy**: In **View 6 (`6 VRP & Dispatch OR`)**, inspect Cost-First (`68.77 km`) vs Balanced (`91.32 km`, Gini `0.0131`) regimes to balance rider fairness and fleet fuel during dinner peak.
3. **Ask Copilot**: In **View 8**, ask natural questions such as `"Aaj DHA hub mein late deliveries kyun barh gayi?"` or fetch the daily shift briefing.

### B. Delivery Rider Mobile View (View 9 Right Top)
1. Select your rider ID (e.g., `RDR-0142`), inspect current load vs the **25 kg bike limit** and your scheduled **30-minute Zuhr break**.
2. GPS pings automatically trigger a **150 m geofence arrival alert** as you approach the drop point; click **Mark Delivered** upon handover to free capacity immediately.

### C. Customer Tracking & UrduLish Support (View 8 & View 9 Right Bottom)
1. Enter your order ID (e.g. `ORD-1001`) in **Customer Tracking Page** to view verified rider coordinates and live calibrated ETA range (`25–35 min`).
2. Message `"Mera parcel ORD-1001 kahan hai?"`, `"reschedule"`, or `"COD confirm hai"` in the **UrduLish Customer Agent** — every status and ETA comes strictly from tool lookups.

---

## 3. Future Enhancements (Roadmap Phase 2)
1. **Multi-Merchant Multi-Pickup Consolidation**: Extend PDPTW solver constraints for grocery + dark-store multi-stop pickups with cold-chain temperature timeouts.
2. **Real-Time Traffic Telemetry & Rain Radar Fusion**: Replace hourly static speed multipliers with live probe-speed aggregation from the 800-rider GPS stream.
3. **WhatsApp Business Cloud API Integration**: Connect `UrduLishDeliveryAgent` and automated high-risk COD confirmation directly to customer WhatsApp webhooks.
4. **Contextual Bandit / Offline-RL Fine-Tuning**: Train offline Q-learning from historical switchback logs to eliminate cold-start exploration variance observed in pure online PPO.
