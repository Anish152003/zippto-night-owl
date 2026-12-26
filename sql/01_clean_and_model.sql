-- ============================================================================
-- Zippto Night Owl: Data Cleaning, Normalization & Analytical Modeling (DuckDB)
-- ============================================================================
-- Raw inputs expected in data_raw/:
--   orders.csv, customers.csv, stores.csv, riders.csv,
--   experiment_assignment.csv, cost_rider_by_hour.csv, cost_sheet.json

-- 1. Load raw tables (keep created_at as VARCHAR so DuckDB never silently shifts to host TZ)
CREATE OR REPLACE TABLE raw_orders AS
SELECT * FROM read_csv_auto('data_raw/orders.csv', header=true, types={'created_at': 'VARCHAR'});

CREATE OR REPLACE TABLE dim_customers AS
SELECT * FROM read_csv_auto('data_raw/customers.csv', header=true);

CREATE OR REPLACE TABLE dim_stores AS
SELECT * FROM read_csv_auto('data_raw/stores.csv', header=true);

CREATE OR REPLACE TABLE dim_riders AS
SELECT * FROM read_csv_auto('data_raw/riders.csv', header=true);

CREATE OR REPLACE TABLE dim_experiment AS
SELECT * FROM read_csv_auto('data_raw/experiment_assignment.csv', header=true);

CREATE OR REPLACE TABLE cost_rider_by_hour AS
SELECT * FROM read_csv_auto('data_raw/cost_rider_by_hour.csv', header=true);

-- 2. Standardize cities & convert UTC (legacy_pos) -> IST (+05:30)
CREATE OR REPLACE TABLE orders_normalized AS
SELECT
    order_id,
    REGEXP_REPLACE(order_id, '-R$', '') AS base_order_id,
    customer_id,
    store_id,
    rider_id,
    city AS city_raw,
    CASE
        WHEN TRIM(LOWER(city)) IN ('bengaluru', 'bangalore', 'blr') THEN 'Bengaluru'
        WHEN TRIM(LOWER(city)) IN ('mumbai', 'bombay') THEN 'Mumbai'
        WHEN TRIM(LOWER(city)) IN ('gurugram', 'gurgaon') THEN 'Gurugram'
        WHEN TRIM(LOWER(city)) IN ('hyderabad', 'hyd') THEN 'Hyderabad'
        ELSE TRIM(city)
    END AS city,
    CAST(created_at AS VARCHAR) AS created_at_raw,
    source_system,
    (source_system = 'legacy_pos' OR ENDS_WITH(CAST(created_at AS VARCHAR), 'Z')) AS is_utc_source,
    CASE
        WHEN source_system = 'legacy_pos' OR ENDS_WITH(CAST(created_at AS VARCHAR), 'Z')
            THEN CAST(REPLACE(REPLACE(CAST(created_at AS VARCHAR), 'T', ' '), 'Z', '') AS TIMESTAMP)
                 + INTERVAL 5 HOURS + INTERVAL 30 MINUTES
        ELSE CAST(REPLACE(CAST(created_at AS VARCHAR), 'T', ' ') AS TIMESTAMP)
    END AS created_at_ist,
    status,
    CAST(gmv AS DOUBLE) AS gmv,
    CAST(discount AS DOUBLE) AS discount,
    CAST(delivery_fee AS DOUBLE) AS delivery_fee,
    NULLIF(TRIM(CAST(promo_code AS VARCHAR)), '') AS promo_code,
    CAST(promised_minutes AS INTEGER) AS promised_minutes,
    CAST(delivered_minutes AS DOUBLE) AS delivered_minutes,
    CAST(is_test AS BOOLEAN) AS is_test
FROM raw_orders;

-- 3. Deduplicate on (order_id, status) after normalization
--    Note: all 3,702 duplicate rows (1,133 exact raw + 2,569 cross-system/spelling)
--    are 100% identical across all fields after normalizing city and timestamp.
CREATE OR REPLACE TABLE orders_deduped AS
WITH ranked AS (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY order_id, status
            ORDER BY CASE WHEN source_system = 'app' THEN 0 ELSE 1 END, created_at_ist
        ) AS rn
    FROM orders_normalized
)
SELECT * EXCLUDE (rn)
FROM ranked
WHERE rn = 1;

-- 4. Remove QA / test orders (is_test = TRUE, customer_id = 'C_TEST_QA', gmv = 1.0)
CREATE OR REPLACE TABLE orders_clean AS
SELECT
    *,
    CAST(created_at_ist AS DATE) AS order_date_ist,
    EXTRACT(HOUR FROM created_at_ist)::INTEGER AS hour_ist,
    (EXTRACT(HOUR FROM created_at_ist)::INTEGER BETWEEN 0 AND 3) AS is_night,
    CASE
        WHEN EXTRACT(HOUR FROM created_at_ist)::INTEGER BETWEEN 0 AND 3 THEN 'Night (00-04)'
        WHEN EXTRACT(HOUR FROM created_at_ist)::INTEGER BETWEEN 4 AND 7 THEN 'Early Morning (04-08)'
        WHEN EXTRACT(HOUR FROM created_at_ist)::INTEGER BETWEEN 8 AND 11 THEN 'Morning (08-12)'
        WHEN EXTRACT(HOUR FROM created_at_ist)::INTEGER BETWEEN 12 AND 15 THEN 'Afternoon (12-16)'
        WHEN EXTRACT(HOUR FROM created_at_ist)::INTEGER BETWEEN 16 AND 19 THEN 'Evening (16-20)'
        ELSE 'Late Evening (20-24)'
    END AS hour_band,
    (created_at_ist >= TIMESTAMP '2026-09-28 00:00:00') AS since_launch,
    (FLOOR(DATEDIFF('day', DATE '2026-08-03', CAST(created_at_ist AS DATE)) / 7)::INTEGER + 1) AS week_num,
    CAST(DATE '2026-08-03' + INTERVAL (FLOOR(DATEDIFF('day', DATE '2026-08-03', CAST(created_at_ist AS DATE)) / 7)::INTEGER * 7) DAY AS DATE) AS week_start
FROM orders_deduped
WHERE NOT is_test;

-- 5. Aggregate refunds linked to original order_id (strip '-R' suffix)
--    CRITICAL: Refund timestamps are +6 hours after order timestamps!
--    Always attribute refunds to the original order's time window and date.
CREATE OR REPLACE TABLE refunds_by_order AS
SELECT
    base_order_id AS order_id,
    COUNT(*) AS refund_row_count,
    -SUM(gmv) AS refund_gmv,
    MIN(created_at_ist) AS refund_created_at_ist
FROM orders_clean
WHERE status = 'REFUNDED'
GROUP BY base_order_id;

-- 6. Build full store-night spine since launch (16 night-enabled stores x 56 nights = 896)
--    Includes store-nights with 0 orders if any exist.
CREATE OR REPLACE TABLE night_calendar AS
SELECT CAST(d AS DATE) AS night_date
FROM generate_series(DATE '2026-09-28', DATE '2026-11-22', INTERVAL 1 DAY) AS t(d);

CREATE OR REPLACE TABLE store_night_spine AS
WITH store_night_orders AS (
    SELECT
        store_id,
        order_date_ist AS night_date,
        COUNT(*) AS orders_count
    FROM orders_clean
    WHERE status = 'DELIVERED'
      AND since_launch
      AND is_night
    GROUP BY store_id, order_date_ist
)
SELECT
    s.store_id,
    s.city,
    nc.night_date,
    (FLOOR(DATEDIFF('day', DATE '2026-08-03', nc.night_date) / 7)::INTEGER + 1) AS week_num,
    2300.0 AS store_night_cost,
    COALESCE(sno.orders_count, 0) AS orders_count,
    CASE WHEN COALESCE(sno.orders_count, 0) = 0 THEN 1 ELSE 0 END AS is_zero_order_store_night
FROM dim_stores s
CROSS JOIN night_calendar nc
LEFT JOIN store_night_orders sno
    ON s.store_id = sno.store_id
   AND nc.night_date = sno.night_date
WHERE s.night_enabled = TRUE;

-- 7. Enriched delivered-orders fact table (primary analytical table)
CREATE OR REPLACE TABLE delivered_orders_enriched AS
SELECT
    o.order_id,
    o.customer_id,
    o.store_id,
    o.rider_id,
    o.city,
    o.created_at_ist,
    o.order_date_ist,
    o.hour_ist,
    o.is_night,
    CASE WHEN o.is_night THEN 'Night' ELSE 'Day' END AS day_night,
    o.hour_band,
    o.since_launch,
    o.week_num,
    o.week_start,
    o.source_system,
    o.gmv,
    o.discount,
    o.delivery_fee,
    o.promo_code,
    COALESCE(o.promo_code, 'NONE') AS promo_code_clean,
    o.promised_minutes,
    o.delivered_minutes,
    (o.delivered_minutes <= o.promised_minutes) AS is_on_time,
    COALESCE(r.refund_row_count, 0) > 0 AS is_refunded,
    COALESCE(r.refund_gmv, 0.0) AS refund_gmv,
    o.gmv - COALESCE(r.refund_gmv, 0.0) AS net_gmv,
    c.signup_date,
    s.night_enabled,
    e.experiment_group,
    e.assigned_at AS experiment_assigned_at,
    -- Unit economics per cost_sheet.json
    0.22 * (o.gmv - o.discount) + o.delivery_fee AS net_revenue,
    cr.rider_cost_per_order AS rider_cost,
    7.0 AS packaging_cost,
    CASE
        WHEN o.since_launch AND o.is_night AND sns.orders_count > 0
            THEN sns.store_night_cost / sns.orders_count
        ELSE 0.0
    END AS night_store_cost_alloc,
    -- Variable CM (before fixed night store cost)
    (0.22 * (o.gmv - o.discount) + o.delivery_fee) - cr.rider_cost_per_order - 7.0 AS cm_before_store,
    -- Headline CM per cost_sheet.json
    (0.22 * (o.gmv - o.discount) + o.delivery_fee)
        - cr.rider_cost_per_order
        - 7.0
        - CASE WHEN o.since_launch AND o.is_night AND sns.orders_count > 0
               THEN sns.store_night_cost / sns.orders_count
               ELSE 0.0 END AS contribution_margin,
    -- Refund-adjusted CM sensitivities
    (0.22 * (o.gmv - o.discount - COALESCE(r.refund_gmv, 0.0)) + o.delivery_fee)
        - cr.rider_cost_per_order
        - 7.0
        - CASE WHEN o.since_launch AND o.is_night AND sns.orders_count > 0
               THEN sns.store_night_cost / sns.orders_count
               ELSE 0.0 END AS cm_refund_margin_lost,
    (0.22 * (o.gmv - o.discount) + o.delivery_fee)
        - COALESCE(r.refund_gmv, 0.0)
        - cr.rider_cost_per_order
        - 7.0
        - CASE WHEN o.since_launch AND o.is_night AND sns.orders_count > 0
               THEN sns.store_night_cost / sns.orders_count
               ELSE 0.0 END AS cm_refund_full_absorbed
FROM orders_clean o
LEFT JOIN refunds_by_order r ON o.order_id = r.order_id
LEFT JOIN dim_customers c ON o.customer_id = c.customer_id
LEFT JOIN dim_stores s ON o.store_id = s.store_id
LEFT JOIN dim_experiment e ON o.customer_id = e.customer_id
LEFT JOIN cost_rider_by_hour cr ON o.hour_ist = cr.hour
LEFT JOIN store_night_spine sns
    ON o.store_id = sns.store_id
   AND o.order_date_ist = sns.night_date
   AND o.since_launch
   AND o.is_night
WHERE o.status = 'DELIVERED';
