# RaftarExpress Data Dictionary

All spatial columns use **SRID 4326 (WGS 84)** unless otherwise noted.

## 1. `hubs`
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `hub_id` | `VARCHAR(32)` | PK | Unique hub identifier (e.g., `HUB-LHR-01`) |
| `hub_name` | `VARCHAR(128)` | NOT NULL | Hub name (e.g., `DHA Phase 5 Hub`) |
| `area_name` | `VARCHAR(128)` | NOT NULL | Lahore zone/locality |
| `latitude` | `DOUBLE PRECISION` | NOT NULL | Hub latitude |
| `longitude` | `DOUBLE PRECISION` | NOT NULL | Hub longitude |
| `location` | `GEOMETRY(POINT, 4326)` | GiST Index | Spatial point |
| `h3_index` | `VARCHAR(16)` | B-Tree Index | H3 cell index (Resolution 8) |
| `operational_capacity` | `INTEGER` | NOT NULL | Max daily order capacity |
| `open_hour` | `SMALLINT` | NOT NULL | Opening hour (0-23) |
| `close_hour` | `SMALLINT` | NOT NULL | Closing hour (0-23) |

## 2. `riders`
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `rider_id` | `VARCHAR(32)` | PK | Unique rider ID (`RDR-0001` .. `RDR-0800`) |
| `hub_id` | `VARCHAR(32)` | FK -> `hubs.hub_id`, Index | Assigned home hub |
| `vehicle_type` | `VARCHAR(32)` | NOT NULL | `motorcycle` (92%), `bicycle` (3%), `van` (5%) |
| `shift_name` | `VARCHAR(32)` | NOT NULL | `morning`, `afternoon`, `evening`, `ramadan_night` |
| `shift_start_hour` | `SMALLINT` | NOT NULL | Shift start hour (0-23) |
| `shift_end_hour` | `SMALLINT` | NOT NULL | Shift end hour (0-23) |
| `is_available` | `BOOLEAN` | NOT NULL | Active availability flag |
| `historical_utilisation` | `DOUBLE PRECISION` | NOT NULL | Baseline utilisation ratio `[0, 1]` |
| `home_latitude` | `DOUBLE PRECISION` | NOT NULL | Base latitude |
| `home_longitude` | `DOUBLE PRECISION` | NOT NULL | Base longitude |
| `location` | `GEOMETRY(POINT, 4326)` | GiST Index | Base spatial point |
| `h3_index` | `VARCHAR(16)` | B-Tree Index | H3 cell index (Resolution 8) |

## 3. `orders`
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `order_id` | `VARCHAR(40)` | PK | Unique order ID |
| `order_timestamp` | `TIMESTAMPTZ` | NOT NULL, Index | Order creation time (PKT/UTC+5) |
| `customer_address` | `TEXT` | NOT NULL | Synthetic Pakistani address |
| `customer_segment` | `VARCHAR(32)` | NOT NULL | Synthetic behavioural segment (`reliable`, `price_sensitive`, `impatient`, `new_user`) |
| `dest_latitude` | `DOUBLE PRECISION` | NOT NULL | Destination latitude |
| `dest_longitude` | `DOUBLE PRECISION` | NOT NULL | Destination longitude |
| `destination` | `GEOMETRY(POINT, 4326)` | GiST Index | Destination point |
| `hub_id` | `VARCHAR(32)` | FK -> `hubs.hub_id`, Index | Origin fulfillment hub |
| `rider_id` | `VARCHAR(32)` | FK -> `riders.rider_id`, Index, NULL | Assigned rider |
| `order_value_pkr` | `NUMERIC(10, 2)` | NOT NULL | Order value in PKR |
| `payment_method` | `VARCHAR(16)` | NOT NULL | `COD` or `PREPAID` |
| `cod_amount_pkr` | `NUMERIC(10, 2)` | NOT NULL | Cash-on-delivery amount (0 if PREPAID) |
| `h3_index` | `VARCHAR(16)` | B-Tree Index | Destination H3 cell (Resolution 8) |
| `delivery_status` | `VARCHAR(32)` | NOT NULL, Index | `delivered`, `failed`, `cancelled`, `cod_refused`, `pending` |

## 4. `deliveries`
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `delivery_id` | `VARCHAR(40)` | PK | Unique delivery ID |
| `order_id` | `VARCHAR(40)` | FK -> `orders.order_id`, UNIQUE | Associated order |
| `rider_id` | `VARCHAR(32)` | FK -> `riders.rider_id`, Index | Executing rider |
| `dispatch_timestamp` | `TIMESTAMPTZ` | NOT NULL, Index | Rider dispatch time |
| `pickup_timestamp` | `TIMESTAMPTZ` | NOT NULL | Hub pickup time (`>= dispatch`) |
| `delivery_timestamp` | `TIMESTAMPTZ` | NULL, Index | Completion/attempt time (`>= pickup`) |
| `estimated_duration_min` | `DOUBLE PRECISION` | NOT NULL | Promised/estimated ETA in minutes |
| `actual_duration_min` | `DOUBLE PRECISION` | NULL | Actual duration in minutes |
| `road_distance_km` | `DOUBLE PRECISION` | NOT NULL | Road distance in km |
| `delivery_outcome` | `VARCHAR(32)` | NOT NULL, Index | `delivered_on_time`, `delivered_late`, `failed_address`, `failed_customer_unavailable`, `cod_refused`, `cancelled` |
| `failure_reason` | `VARCHAR(128)` | NULL | Reason when not delivered |
| `cod_refused` | `BOOLEAN` | NOT NULL, Index | True if COD payment was refused |

## 5. `traffic_observations`
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `observation_id` | `BIGSERIAL` | PK | Surrogate key |
| `observed_at` | `TIMESTAMPTZ` | NOT NULL, Index | Hourly observation timestamp |
| `h3_index` | `VARCHAR(16)` | NOT NULL, Index | H3 cell (Resolution 8) |
| `traffic_multiplier` | `DOUBLE PRECISION` | NOT NULL | Travel-time multiplier (`>= 1.0`) |
| `weather_condition` | `VARCHAR(32)` | NOT NULL | `clear`, `light_rain`, `heavy_rain`, `smog` |
| `congestion_category` | `VARCHAR(32)` | NOT NULL | `free_flow`, `moderate`, `heavy`, `severe` |

## 6. `road_segments`
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `segment_id` | `BIGSERIAL` | PK | Surrogate key |
| `osmid` | `BIGINT` | Index | OpenStreetMap way ID |
| `u_node` | `BIGINT` | NOT NULL | Start OSM node ID |
| `v_node` | `BIGINT` | NOT NULL | End OSM node ID |
| `name` | `VARCHAR(256)` | NULL | Road name |
| `highway_type` | `VARCHAR(64)` | NOT NULL, Index | OSM highway tag |
| `length_m` | `DOUBLE PRECISION` | NOT NULL | Metric length in metres (UTM 43N) |
| `speed_kph` | `DOUBLE PRECISION` | NOT NULL | Estimated speed km/h |
| `travel_time_s` | `DOUBLE PRECISION` | NOT NULL | Free-flow travel time in seconds |
| `geometry` | `GEOMETRY(LINESTRING, 4326)` | GiST Index | Segment geometry |

## 7. `landmarks`
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `landmark_id` | `VARCHAR(40)` | PK | OSM element ID or synthetic ref |
| `name` | `VARCHAR(256)` | NOT NULL, Index | Landmark name |
| `normalized_name` | `VARCHAR(256)` | NOT NULL, Index | Lowercased/normalized name |
| `category` | `VARCHAR(64)` | NOT NULL, Index | `mall`, `hospital`, `university`, `market`, `park`, `road`, `transit`, `commercial` |
| `latitude` | `DOUBLE PRECISION` | NOT NULL | Latitude |
| `longitude` | `DOUBLE PRECISION` | NOT NULL | Longitude |
| `location` | `GEOMETRY(POINT, 4326)` | GiST Index | Point geometry |
| `h3_index` | `VARCHAR(16)` | Index | H3 cell (Resolution 8) |

## 8. `address_records`
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `record_id` | `BIGSERIAL` | PK | Surrogate key |
| `original_address` | `TEXT` | NOT NULL | Raw input address |
| `normalized_address` | `TEXT` | NOT NULL | Normalized address |
| `parsed_components` | `JSONB` | NOT NULL | Structured Pydantic fields |
| `matched_landmark` | `VARCHAR(256)` | NULL | Matched OSM landmark |
| `geocoding_provider` | `VARCHAR(64)` | NOT NULL | `nominatim`, `landmark_fallback`, `unresolved` |
| `latitude` | `DOUBLE PRECISION` | NULL | Resolved latitude |
| `longitude` | `DOUBLE PRECISION` | NULL | Resolved longitude |
| `location` | `GEOMETRY(POINT, 4326)` | GiST Index, NULL | Resolved geometry |
| `confidence_score` | `DOUBLE PRECISION` | NOT NULL | Score in `[0, 1]` |
| `confidence_category` | `VARCHAR(32)` | NOT NULL | `High`, `Medium`, `Low`, `Unresolved` |
| `resolution_method` | `VARCHAR(64)` | NOT NULL | Method used |
| `failure_reason` | `TEXT` | NULL | Failure detail if unresolved |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | Processing timestamp |

## 9. `address_evaluations`
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `eval_id` | `BIGSERIAL` | PK | Surrogate key |
| `sample_id` | `VARCHAR(32)` | UNIQUE, NOT NULL | Benchmark sample ID (`EVAL-001` .. `EVAL-200`) |
| `category` | `VARCHAR(64)` | NOT NULL, Index | Pattern category (`complete`, `incomplete`, `landmark_dependent`, `roman_urdu`, `abbreviated`, `ambiguous`, `misspelled`, `missing_street`) |
| `original_address` | `TEXT` | NOT NULL | Synthetic test address |
| `ground_truth_lat` | `DOUBLE PRECISION` | NOT NULL | Reference latitude (OSM-anchored) |
| `ground_truth_lon` | `DOUBLE PRECISION` | NOT NULL | Reference longitude (OSM-anchored) |
| `predicted_lat` | `DOUBLE PRECISION` | NULL | Geocoder output latitude |
| `predicted_lon` | `DOUBLE PRECISION` | NULL | Geocoder output longitude |
| `error_metres` | `DOUBLE PRECISION` | NULL | Haversine error in metres |
| `confidence_score` | `DOUBLE PRECISION` | NOT NULL | Predicted confidence |
| `within_100m` | `BOOLEAN` | NOT NULL | True if resolved & error <= 100m |
| `within_250m` | `BOOLEAN` | NOT NULL | True if resolved & error <= 250m |

## 10. `h3_cells`
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `h3_index` | `VARCHAR(16)` | PK | H3 cell ID (Resolution 8) |
| `resolution` | `SMALLINT` | NOT NULL | H3 resolution (8) |
| `center_lat` | `DOUBLE PRECISION` | NOT NULL | Cell centroid latitude |
| `center_lon` | `DOUBLE PRECISION` | NOT NULL | Cell centroid longitude |
| `boundary` | `GEOMETRY(POLYGON, 4326)` | GiST Index | Hexagonal polygon |
| `zone_label` | `VARCHAR(128)` | NULL | Nearest Lahore locality label |

## 11. `operational_events`
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `event_id` | `BIGSERIAL` | PK | Surrogate key |
| `event_date` | `DATE` | NOT NULL, Index | Calendar date |
| `event_type` | `VARCHAR(64)` | NOT NULL, Index | `ramadan`, `rain`, `flash_sale`, `mega_sale`, `weekend_promo` |
| `description` | `TEXT` | NOT NULL | Scenario details |
| `demand_multiplier` | `DOUBLE PRECISION` | NOT NULL | Demand scaling factor |
| `speed_multiplier` | `DOUBLE PRECISION` | NOT NULL | Rider speed scaling factor |
