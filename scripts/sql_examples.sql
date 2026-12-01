-- Common Operational Queries for RaftarExpress (PostgreSQL + PostGIS)

-- 1. Orders and Late Delivery Rate by H3 Cell (with minimum sample size threshold >= 30)
SELECT
    o.h3_index,
    COUNT(*) AS total_orders,
    AVG(d.actual_duration_min) AS avg_duration_min,
    PERCENTILE_CONT(0.90) WITHIN GROUP (ORDER BY d.actual_duration_min) AS p90_duration_min,
    SUM(CASE WHEN d.delivery_outcome = 'delivered_late' THEN 1 ELSE 0 END)::FLOAT / COUNT(*) AS late_rate
FROM orders o
JOIN deliveries d ON o.order_id = d.order_id
GROUP BY o.h3_index
HAVING COUNT(*) >= 30
ORDER BY late_rate DESC
LIMIT 20;

-- 2. COD Refusal Rate by Hour of Day and Payment Segment
SELECT
    EXTRACT(HOUR FROM o.order_timestamp) AS order_hour,
    o.customer_segment,
    COUNT(*) AS cod_orders,
    SUM(CASE WHEN d.cod_refused THEN 1 ELSE 0 END) AS refusals,
    ROUND(100.0 * SUM(CASE WHEN d.cod_refused THEN 1 ELSE 0 END) / COUNT(*), 2) AS refusal_pct
FROM orders o
JOIN deliveries d ON o.order_id = d.order_id
WHERE o.payment_method = 'COD'
GROUP BY 1, 2
ORDER BY 1, refusal_pct DESC;

-- 3. PostGIS Spatial Query: Orders within 2 km of DHA Phase 5 Hub (SRID 4326 -> geography)
SELECT
    o.order_id,
    o.delivery_status,
    ST_Distance(o.destination::geography, h.location::geography) / 1000.0 AS straight_km
FROM orders o
JOIN hubs h ON o.hub_id = h.hub_id
WHERE h.hub_id = 'HUB-LHR-01'
  AND ST_DWithin(o.destination::geography, h.location::geography, 2000)
LIMIT 50;

-- 4. Rider Supply vs Demand by H3 Cell during Dinner Peak (18:30 - 22:30)
WITH demand AS (
    SELECT h3_index, COUNT(*) AS peak_orders
    FROM orders
    WHERE EXTRACT(HOUR FROM order_timestamp) BETWEEN 18 AND 22
    GROUP BY h3_index
),
supply AS (
    SELECT h3_index, COUNT(*) AS available_riders
    FROM riders
    WHERE is_available = TRUE
    GROUP BY h3_index
)
SELECT
    d.h3_index,
    d.peak_orders,
    COALESCE(s.available_riders, 0) AS available_riders,
    ROUND(d.peak_orders::NUMERIC / GREATEST(COALESCE(s.available_riders, 0), 1), 2) AS orders_per_rider
FROM demand d
LEFT JOIN supply s ON d.h3_index = s.h3_index
ORDER BY orders_per_rider DESC
LIMIT 20;
