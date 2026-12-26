-- ============================================================================
-- Zippto Night Owl: Exact SQL Queries for Business Questions Q1 - Q12
-- ============================================================================
-- Runs against zippto.duckdb built by sql/01_clean_and_model.sql

-- Q1: How many delivered orders are there after cleaning (all 16 weeks)?
SELECT COUNT(*) AS delivered_orders_all_16_weeks
FROM delivered_orders_enriched;

-- Q2: Net GMV (GMV minus refunds) by city since launch, ranked.
SELECT
    city,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund_gmv), 2) AS refunded_gmv,
    ROUND(SUM(net_gmv), 2) AS net_gmv,
    RANK() OVER (ORDER BY SUM(net_gmv) DESC) AS city_rank
FROM delivered_orders_enriched
WHERE since_launch
GROUP BY city
ORDER BY city_rank;

-- Q3: Share of orders since launch that are night orders (%).
SELECT
    COUNT(*) AS total_orders_since_launch,
    SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders,
    SUM(CASE WHEN NOT is_night THEN 1 ELSE 0 END) AS day_orders,
    ROUND(100.0 * SUM(CASE WHEN is_night THEN 1 ELSE 0 END) / COUNT(*), 4) AS night_order_share_pct
FROM delivered_orders_enriched
WHERE since_launch;

-- Q4: Average order value (GMV) of night and of day orders since launch.
SELECT
    day_night,
    COUNT(*) AS orders,
    ROUND(SUM(gmv), 2) AS total_gmv,
    ROUND(AVG(gmv), 2) AS aov_gmv,
    ROUND(AVG(discount), 2) AS avg_discount,
    ROUND(AVG(delivery_fee), 2) AS avg_delivery_fee
FROM delivered_orders_enriched
WHERE since_launch
GROUP BY day_night
ORDER BY day_night DESC;

-- Q5: On-time % (delivered within promised minutes) for night and day orders since launch.
SELECT
    day_night,
    COUNT(*) AS orders,
    SUM(CASE WHEN is_on_time THEN 1 ELSE 0 END) AS on_time_orders,
    ROUND(100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END), 4) AS on_time_pct,
    ROUND(AVG(promised_minutes), 2) AS avg_promised_min,
    ROUND(AVG(delivered_minutes), 2) AS avg_delivered_min
FROM delivered_orders_enriched
WHERE since_launch
GROUP BY day_night
ORDER BY day_night DESC;

-- Q6: Contribution margin per order for night and day orders since launch
--     (including ALL store-nights, even zero-order store-nights, via store_night_spine).
WITH order_econ AS (
    SELECT
        day_night,
        COUNT(*) AS orders,
        SUM(net_revenue) AS total_net_revenue,
        SUM(rider_cost) AS total_rider_cost,
        SUM(packaging_cost) AS total_packaging_cost,
        SUM(cm_before_store) AS total_cm_before_store
    FROM delivered_orders_enriched
    WHERE since_launch
    GROUP BY day_night
),
store_fixed AS (
    SELECT
        'Night' AS day_night,
        COUNT(*) AS total_store_nights,
        SUM(is_zero_order_store_night) AS zero_order_store_nights,
        SUM(store_night_cost) AS total_store_cost
    FROM store_night_spine
)
SELECT
    o.day_night,
    o.orders,
    ROUND(o.total_net_revenue / o.orders, 2) AS net_revenue_per_order,
    ROUND(o.total_rider_cost / o.orders, 2) AS rider_cost_per_order,
    ROUND(o.total_packaging_cost / o.orders, 2) AS packaging_cost_per_order,
    ROUND(COALESCE(sf.total_store_cost, 0.0) / o.orders, 2) AS night_store_cost_per_order,
    ROUND(o.total_cm_before_store / o.orders, 2) AS cm_before_store_per_order,
    ROUND((o.total_cm_before_store - COALESCE(sf.total_store_cost, 0.0)) / o.orders, 2) AS contribution_margin_per_order,
    ROUND(o.total_cm_before_store - COALESCE(sf.total_store_cost, 0.0), 2) AS total_contribution_margin,
    COALESCE(sf.total_store_nights, 0) AS total_store_nights,
    COALESCE(sf.zero_order_store_nights, 0) AS zero_order_store_nights
FROM order_econ o
LEFT JOIN store_fixed sf ON o.day_night = sf.day_night
ORDER BY o.day_night DESC;

-- Q7: Which city has the most negative contribution margin per night order?
WITH city_night AS (
    SELECT
        city,
        COUNT(*) AS night_orders,
        SUM(net_revenue) AS total_net_revenue,
        SUM(rider_cost) AS total_rider_cost,
        SUM(packaging_cost) AS total_packaging_cost,
        SUM(cm_before_store) AS total_cm_before_store
    FROM delivered_orders_enriched
    WHERE since_launch AND is_night
    GROUP BY city
),
city_store_cost AS (
    SELECT
        city,
        COUNT(*) AS store_nights,
        SUM(is_zero_order_store_night) AS zero_order_store_nights,
        SUM(store_night_cost) AS total_store_cost
    FROM store_night_spine
    GROUP BY city
)
SELECT
    n.city,
    n.night_orders,
    sc.store_nights,
    ROUND(n.total_net_revenue / n.night_orders, 2) AS net_rev_per_order,
    ROUND(n.total_rider_cost / n.night_orders, 2) AS rider_cost_per_order,
    ROUND(n.total_packaging_cost / n.night_orders, 2) AS pkg_cost_per_order,
    ROUND(sc.total_store_cost / n.night_orders, 2) AS store_cost_per_order,
    ROUND(n.total_cm_before_store / n.night_orders, 2) AS cm_before_store_per_order,
    ROUND((n.total_cm_before_store - sc.total_store_cost) / n.night_orders, 2) AS contribution_margin_per_order,
    ROUND(n.total_cm_before_store - sc.total_store_cost, 2) AS total_cm
FROM city_night n
JOIN city_store_cost sc ON n.city = sc.city
ORDER BY contribution_margin_per_order ASC;

-- Q8: Night repeat rate (% of customers with >=1 night order since launch who placed >=2).
WITH cust_night AS (
    SELECT
        customer_id,
        COUNT(*) AS night_orders
    FROM delivered_orders_enriched
    WHERE since_launch AND is_night
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS night_customers,
    SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_night_customers,
    ROUND(100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 4) AS night_repeat_rate_pct,
    ROUND(AVG(night_orders), 4) AS avg_night_orders_per_night_customer
FROM cust_night;

-- Q9: Refund rate (refunded GMV as % of GMV) for night and day orders since launch.
--     Refunds attributed to original order's time window via base_order_id linkage.
SELECT
    day_night,
    COUNT(*) AS orders,
    SUM(CASE WHEN is_refunded THEN 1 ELSE 0 END) AS refunded_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund_gmv), 2) AS refunded_gmv,
    ROUND(100.0 * SUM(refund_gmv) / SUM(gmv), 4) AS refund_rate_gmv_pct,
    ROUND(100.0 * SUM(CASE WHEN is_refunded THEN 1 ELSE 0 END) / COUNT(*), 4) AS refund_order_rate_pct
FROM delivered_orders_enriched
WHERE since_launch
GROUP BY day_night
ORDER BY day_night DESC;

-- Q10: How many duplicate order rows did you remove?
SELECT
    (SELECT COUNT(*) FROM raw_orders) AS raw_rows,
    (SELECT COUNT(*) FROM orders_deduped) AS deduped_rows,
    (SELECT COUNT(*) FROM raw_orders) - (SELECT COUNT(*) FROM orders_deduped) AS duplicates_removed_total,
    (SELECT COUNT(*) FROM raw_orders)
        - (SELECT COUNT(*) FROM (SELECT DISTINCT * FROM raw_orders)) AS exact_raw_duplicates,
    ((SELECT COUNT(*) FROM raw_orders) - (SELECT COUNT(*) FROM orders_deduped))
        - ((SELECT COUNT(*) FROM raw_orders)
           - (SELECT COUNT(*) FROM (SELECT DISTINCT * FROM raw_orders))) AS cross_system_or_spelling_duplicates;

-- Q11: How many raw rows have timestamps stamped in UTC?
SELECT
    COUNT(*) AS total_raw_rows,
    SUM(CASE WHEN ENDS_WITH(CAST(created_at AS VARCHAR), 'Z') THEN 1 ELSE 0 END) AS utc_rows_z_suffix,
    SUM(CASE WHEN source_system = 'legacy_pos' THEN 1 ELSE 0 END) AS legacy_pos_rows,
    ROUND(100.0 * SUM(CASE WHEN ENDS_WITH(CAST(created_at AS VARCHAR), 'Z') THEN 1 ELSE 0 END) / COUNT(*), 2) AS utc_share_pct
FROM raw_orders;

-- Q12: Experiment — night orders per assigned user in free_delivery vs control since launch, and % lift.
WITH user_night AS (
    SELECT
        e.customer_id,
        e.experiment_group,
        COUNT(o.order_id) AS night_orders
    FROM dim_experiment e
    LEFT JOIN delivered_orders_enriched o
        ON e.customer_id = o.customer_id
       AND o.since_launch
       AND o.is_night
    GROUP BY e.customer_id, e.experiment_group
),
group_stats AS (
    SELECT
        experiment_group,
        COUNT(*) AS assigned_users,
        SUM(night_orders) AS total_night_orders,
        SUM(CASE WHEN night_orders > 0 THEN 1 ELSE 0 END) AS converting_users,
        1.0 * SUM(night_orders) / COUNT(*) AS night_orders_per_assigned_user,
        100.0 * SUM(CASE WHEN night_orders > 0 THEN 1 ELSE 0 END) / COUNT(*) AS conversion_rate_pct
    FROM user_night
    GROUP BY experiment_group
)
SELECT
    g.*,
    ROUND(100.0 * (
        (SELECT night_orders_per_assigned_user FROM group_stats WHERE experiment_group = 'free_delivery')
        / (SELECT night_orders_per_assigned_user FROM group_stats WHERE experiment_group = 'control')
        - 1
    ), 4) AS lift_pct_free_vs_control
FROM group_stats g
ORDER BY experiment_group DESC;
