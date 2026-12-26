"""Comprehensive analytics engine for Zippto Night Owl.

Produces outputs/results.json and outputs/answer_table.md covering:
- M1: Full data quality audit (before/after counts & impact quantification)
- M2: Unit economics (GMV -> CM waterfall by day/night, hour band, city, week, promo, refund sensitivities)
- M3: All 12 business questions with exact SQL queries and answers
- M4: Experiment readout (SRM, pre-launch covariate balance, ITT conversion/frequency/AOV/CM/revenue,
      Welch t-test, two-proportion z-test, bootstrap CIs, week-by-week novelty test, city heterogeneity)
- Bonus 1: Daytime halo analysis (DiD on night adopters vs non-adopters, pre vs post launch, plus ITT check)
- Bonus 2: 4-week night demand forecast (daily night orders + weekly totals + prediction intervals)
"""
from __future__ import annotations

import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.tsa.holtwinters import ExponentialSmoothing

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data_clean" / "zippto.duckdb"
OUT_DIR = ROOT / "outputs"


def _round_dict(obj):
    if isinstance(obj, dict):
        return {k: _round_dict(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_round_dict(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        if np.isnan(obj) or np.isinf(obj):
            return None
        return float(obj)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if hasattr(obj, "isoformat"):
        return obj.isoformat()
    return obj


def welch_diff(a: np.ndarray, b: np.ndarray, label: str) -> dict:
    """Difference (a - b), Welch t-test, 95% CI, and relative lift."""
    n1, n2 = len(a), len(b)
    m1, m2 = float(np.mean(a)), float(np.mean(b))
    v1, v2 = float(np.var(a, ddof=1)), float(np.var(b, ddof=1))
    diff = m1 - m2
    se = float(np.sqrt(v1 / n1 + v2 / n2))
    t_stat, p_val = stats.ttest_ind(a, b, equal_var=False)
    df_w = (v1 / n1 + v2 / n2) ** 2 / ((v1 / n1) ** 2 / (n1 - 1) + (v2 / n2) ** 2 / (n2 - 1))
    t_crit = float(stats.t.ppf(0.975, df_w))
    ci_lo, ci_hi = diff - t_crit * se, diff + t_crit * se
    lift_pct = (m1 / m2 - 1.0) * 100.0 if m2 != 0 else None
    return {
        "metric": label,
        "treatment_mean": m1,
        "control_mean": m2,
        "diff": diff,
        "se": se,
        "ci_95_low": ci_lo,
        "ci_95_high": ci_hi,
        "lift_pct": lift_pct,
        "t_stat": float(t_stat),
        "p_value": float(p_val),
        "n_treatment": int(n1),
        "n_control": int(n2),
        "significant_005": bool(p_val < 0.05),
    }


def prop_diff(x1: int, n1: int, x2: int, n2: int, label: str) -> dict:
    p1, p2 = x1 / n1, x2 / n2
    diff = p1 - p2
    p_pool = (x1 + x2) / (n1 + n2)
    se_pool = float(np.sqrt(p_pool * (1 - p_pool) * (1 / n1 + 1 / n2)))
    z_stat = diff / se_pool if se_pool > 0 else 0.0
    p_val = float(2 * (1 - stats.norm.cdf(abs(z_stat))))
    se_wald = float(np.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2))
    ci_lo, ci_hi = diff - 1.96 * se_wald, diff + 1.96 * se_wald
    return {
        "metric": label,
        "treatment_rate": float(p1),
        "control_rate": float(p2),
        "diff_pp": float(diff * 100.0),
        "ci_95_low_pp": float(ci_lo * 100.0),
        "ci_95_high_pp": float(ci_hi * 100.0),
        "lift_pct": float((p1 / p2 - 1.0) * 100.0) if p2 > 0 else None,
        "z_stat": float(z_stat),
        "p_value": float(p_val),
        "n_treatment": int(n1),
        "n_control": int(n2),
        "significant_005": bool(p_val < 0.05),
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB_PATH), read_only=True)

    results: dict = {}

    # ------------------------------------------------------------------
    # M1: DATA QUALITY AUDIT
    # ------------------------------------------------------------------
    raw_rows = con.execute("SELECT COUNT(*) FROM raw_orders").fetchone()[0]
    exact_dups = con.execute(
        "SELECT COUNT(*) - (SELECT COUNT(*) FROM (SELECT DISTINCT * FROM raw_orders)) FROM raw_orders"
    ).fetchone()[0]
    after_dedup = con.execute("SELECT COUNT(*) FROM orders_deduped").fetchone()[0]
    total_dups = raw_rows - after_dedup
    cross_dups = total_dups - exact_dups
    dup_by_status = con.execute("""
        SELECT status,
               COUNT(*) AS raw_cnt,
               COUNT(DISTINCT order_id) AS unique_cnt,
               COUNT(*) - COUNT(DISTINCT order_id) AS dup_rows
        FROM orders_normalized
        GROUP BY status ORDER BY status
    """).df().to_dict("records")
    test_raw = con.execute("SELECT COUNT(*) FROM raw_orders WHERE is_test").fetchone()[0]
    test_dups = con.execute(
        "SELECT COUNT(*) - COUNT(DISTINCT order_id) FROM orders_normalized WHERE is_test"
    ).fetchone()[0]
    test_unique = con.execute("SELECT COUNT(*) FROM orders_deduped WHERE is_test").fetchone()[0]
    after_test = con.execute("SELECT COUNT(*) FROM orders_clean").fetchone()[0]
    status_clean = con.execute(
        "SELECT status, COUNT(*) AS cnt FROM orders_clean GROUP BY status ORDER BY status"
    ).df().to_dict("records")
    utc_raw = con.execute(
        "SELECT COUNT(*) FROM raw_orders WHERE ENDS_WITH(CAST(created_at AS VARCHAR), 'Z')"
    ).fetchone()[0]
    utc_dedup_clean = con.execute(
        "SELECT COUNT(*) FROM orders_clean WHERE is_utc_source"
    ).fetchone()[0]
    utc_shifted_to_night = con.execute("""
        SELECT COUNT(*)
        FROM orders_clean
        WHERE status = 'DELIVERED'
          AND since_launch
          AND is_utc_source
          AND is_night
          AND EXTRACT(HOUR FROM CAST(REPLACE(REPLACE(created_at_raw, 'T', ' '), 'Z', '') AS TIMESTAMP)) NOT BETWEEN 0 AND 3
    """).fetchone()[0]
    city_spelling_rows_changed = con.execute("""
        SELECT COUNT(*) FROM orders_normalized WHERE city_raw <> city
    """).fetchone()[0]
    city_mapping = con.execute("""
        SELECT city_raw, city AS city_clean, COUNT(*) AS raw_rows
        FROM orders_normalized
        GROUP BY city_raw, city
        ORDER BY city_clean, raw_rows DESC
    """).df().to_dict("records")
    refund_trap = con.execute("""
        WITH ref AS (
            SELECT
                o.base_order_id,
                o.created_at_ist AS refund_ts,
                (EXTRACT(HOUR FROM o.created_at_ist)::INT BETWEEN 0 AND 3) AS ref_in_night,
                (o.created_at_ist >= TIMESTAMP '2026-09-28 00:00:00') AS ref_post_launch,
                d.created_at_ist AS order_ts,
                d.is_night AS order_in_night,
                d.since_launch AS order_post_launch,
                -o.gmv AS refund_gmv
            FROM orders_clean o
            JOIN delivered_orders_enriched d ON o.base_order_id = d.order_id
            WHERE o.status = 'REFUNDED'
        )
        SELECT
            COUNT(*) AS total_refunds,
            SUM(CASE WHEN order_in_night THEN 1 ELSE 0 END) AS night_order_refunds,
            SUM(CASE WHEN order_in_night AND NOT ref_in_night THEN 1 ELSE 0 END) AS night_refunds_stamped_day,
            SUM(CASE WHEN NOT order_in_night AND ref_in_night THEN 1 ELSE 0 END) AS day_refunds_stamped_night,
            SUM(CASE WHEN order_post_launch THEN 1 ELSE 0 END) AS refunds_since_launch_by_order_ts,
            SUM(CASE WHEN ref_post_launch THEN 1 ELSE 0 END) AS refunds_since_launch_by_refund_ts
        FROM ref
    """).df().to_dict("records")[0]
    naive_night_orders_no_tz = con.execute("""
        SELECT COUNT(*)
        FROM orders_clean
        WHERE status = 'DELIVERED'
          AND CAST(REPLACE(REPLACE(created_at_raw, 'T', ' '), 'Z', '') AS TIMESTAMP) >= TIMESTAMP '2026-09-28 00:00:00'
          AND EXTRACT(HOUR FROM CAST(REPLACE(REPLACE(created_at_raw, 'T', ' '), 'Z', '') AS TIMESTAMP)) BETWEEN 0 AND 3
    """).fetchone()[0]
    utc_launch_boundary = con.execute("""
        SELECT COUNT(*)
        FROM orders_clean
        WHERE status = 'DELIVERED'
          AND is_utc_source
          AND since_launch
          AND CAST(REPLACE(REPLACE(created_at_raw, 'T', ' '), 'Z', '') AS TIMESTAMP) < TIMESTAMP '2026-09-28 00:00:00'
    """).fetchone()[0]
    promo_check = con.execute("""
        SELECT
            SUM(CASE WHEN promo_code IS NULL AND discount > 0 THEN 1 ELSE 0 END) AS disc_without_promo,
            SUM(CASE WHEN promo_code IS NOT NULL AND discount = 0 THEN 1 ELSE 0 END) AS promo_without_disc,
            SUM(CASE WHEN discount > gmv THEN 1 ELSE 0 END) AS disc_gt_gmv,
            SUM(CASE WHEN delivered_minutes IS NULL THEN 1 ELSE 0 END) AS null_delivered_min
        FROM delivered_orders_enriched
    """).df().to_dict("records")[0]
    cancelled_night = con.execute(
        "SELECT COUNT(*) FROM orders_clean WHERE status='CANCELLED' AND since_launch AND is_night"
    ).fetchone()[0]
    cancelled_day = con.execute(
        "SELECT COUNT(*) FROM orders_clean WHERE status='CANCELLED' AND since_launch AND NOT is_night"
    ).fetchone()[0]
    delivered_night = con.execute(
        "SELECT COUNT(*) FROM delivered_orders_enriched WHERE since_launch AND is_night"
    ).fetchone()[0]
    delivered_day = con.execute(
        "SELECT COUNT(*) FROM delivered_orders_enriched WHERE since_launch AND NOT is_night"
    ).fetchone()[0]

    # Pre-clean naive checks (how badly mistakes distort headline metrics!)
    naive_gmv_raw = con.execute("SELECT SUM(gmv) FROM raw_orders WHERE status = 'DELIVERED'").fetchone()[0]
    clean_gmv_all = con.execute("SELECT SUM(gmv) FROM delivered_orders_enriched").fetchone()[0]
    clean_city_counts = con.execute("SELECT city, COUNT(*) AS cnt FROM delivered_orders_enriched GROUP BY city ORDER BY cnt DESC").df().to_dict("records")

    results["m1_audit"] = {
        "raw_rows": raw_rows,
        "exact_raw_duplicates": exact_dups,
        "cross_system_or_spelling_duplicates": cross_dups,
        "total_duplicates_removed": total_dups,
        "after_dedup_rows": after_dedup,
        "dup_by_status": dup_by_status,
        "test_rows_raw": test_raw,
        "test_rows_dups": test_dups,
        "test_rows_unique_removed": test_unique,
        "after_test_removal_rows": after_test,
        "status_clean_counts": status_clean,
        "utc_rows_raw": utc_raw,
        "utc_rows_clean": utc_dedup_clean,
        "utc_shifted_into_night_delivered": utc_shifted_to_night,
        "utc_shifted_across_launch_boundary": utc_launch_boundary,
        "naive_night_orders_without_tz_fix": naive_night_orders_no_tz,
        "city_spelling_rows_standardized": city_spelling_rows_changed,
        "city_raw_variants": len(city_mapping),
        "city_mapping": city_mapping,
        "clean_city_counts": clean_city_counts,
        "refund_trap": refund_trap,
        "promo_and_null_checks": promo_check,
        "cancelled_since_launch": {
            "night": cancelled_night,
            "day": cancelled_day,
            "night_cancel_rate_pct": 100.0 * cancelled_night / (cancelled_night + delivered_night),
            "day_cancel_rate_pct": 100.0 * cancelled_day / (cancelled_day + delivered_day),
        },
        "naive_vs_clean_all_delivered_gmv": {
            "raw_delivered_gmv": naive_gmv_raw,
            "clean_delivered_gmv": clean_gmv_all,
            "diff": naive_gmv_raw - clean_gmv_all,
        },
    }

    # ------------------------------------------------------------------
    # M3: THE 12 BUSINESS QUESTIONS (execute exact SQL from sql/02_business_questions.sql)
    # ------------------------------------------------------------------
    sql_q = {}
    q_text = (ROOT / "sql" / "02_business_questions.sql").read_text(encoding="utf-8")
    # Parse blocks by -- Q<num>:
    import re
    matches = list(re.finditer(r"^-- (Q\d+):.*$", q_text, flags=re.M))
    for i, m in enumerate(matches):
        qid = m.group(1)
        start = m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(q_text)
        block = q_text[start:end].strip()
        # Extract executable SQL (lines without leading --)
        exec_sql = "\n".join(line for line in block.splitlines() if not line.strip().startswith("--")).strip()
        df_ans = con.execute(exec_sql).df()
        sql_q[qid] = {"sql": exec_sql, "rows": df_ans.to_dict("records")}

    results["questions"] = sql_q

    # ------------------------------------------------------------------
    # M2: UNIT ECONOMICS
    # ------------------------------------------------------------------
    ue_day_night = con.execute("""
        WITH oe AS (
            SELECT
                day_night,
                COUNT(*) AS orders,
                SUM(gmv) AS gmv,
                SUM(discount) AS discount,
                SUM(refund_gmv) AS refund_gmv,
                SUM(delivery_fee) AS delivery_fee,
                SUM(0.22 * (gmv - discount)) AS goods_margin,
                SUM(net_revenue) AS net_revenue,
                SUM(rider_cost) AS rider_cost,
                SUM(packaging_cost) AS packaging_cost,
                SUM(cm_before_store) AS cm_before_store,
                SUM(cm_refund_margin_lost) AS cm_refund_margin_lost,
                SUM(cm_refund_full_absorbed) AS cm_refund_full_absorbed
            FROM delivered_orders_enriched
            WHERE since_launch
            GROUP BY day_night
        ),
        sf AS (
            SELECT 'Night' AS day_night, SUM(store_night_cost) AS store_cost, COUNT(*) AS store_nights
            FROM store_night_spine
        )
        SELECT
            oe.*,
            COALESCE(sf.store_cost, 0.0) AS store_cost,
            COALESCE(sf.store_nights, 0) AS store_nights,
            (oe.cm_before_store - COALESCE(sf.store_cost, 0.0)) AS contribution_margin,
            oe.gmv / oe.orders AS gmv_per_order,
            oe.discount / oe.orders AS discount_per_order,
            oe.refund_gmv / oe.orders AS refund_per_order,
            oe.goods_margin / oe.orders AS goods_margin_per_order,
            oe.delivery_fee / oe.orders AS delivery_fee_per_order,
            oe.net_revenue / oe.orders AS net_rev_per_order,
            oe.rider_cost / oe.orders AS rider_cost_per_order,
            oe.packaging_cost / oe.orders AS packaging_cost_per_order,
            COALESCE(sf.store_cost, 0.0) / oe.orders AS store_cost_per_order,
            oe.cm_before_store / oe.orders AS cm_before_store_per_order,
            (oe.cm_before_store - COALESCE(sf.store_cost, 0.0)) / oe.orders AS cm_per_order,
            oe.cm_refund_margin_lost / oe.orders AS cm_refund_margin_lost_per_order,
            oe.cm_refund_full_absorbed / oe.orders AS cm_refund_full_absorbed_per_order
        FROM oe LEFT JOIN sf ON oe.day_night = sf.day_night
        ORDER BY day_night DESC
    """).df().to_dict("records")

    ue_hour_band = con.execute("""
        SELECT
            hour_band,
            MIN(hour_ist) AS min_hour,
            COUNT(*) AS orders,
            AVG(gmv) AS aov,
            AVG(discount) AS avg_discount,
            AVG(delivery_fee) AS avg_delivery_fee,
            AVG(net_revenue) AS net_rev_per_order,
            AVG(rider_cost) AS rider_cost_per_order,
            AVG(packaging_cost) AS packaging_cost_per_order,
            AVG(night_store_cost_alloc) AS store_cost_per_order,
            AVG(cm_before_store) AS cm_before_store_per_order,
            AVG(contribution_margin) AS cm_per_order,
            SUM(contribution_margin) AS total_cm,
            100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) AS on_time_pct,
            100.0 * SUM(refund_gmv) / SUM(gmv) AS refund_rate_pct
        FROM delivered_orders_enriched
        WHERE since_launch
        GROUP BY hour_band
        ORDER BY min_hour
    """).df().to_dict("records")

    ue_hour = con.execute("""
        SELECT
            hour_ist,
            day_night,
            COUNT(*) AS orders,
            AVG(gmv) AS aov,
            AVG(net_revenue) AS net_rev_per_order,
            AVG(rider_cost) AS rider_cost_per_order,
            AVG(packaging_cost) AS packaging_cost_per_order,
            AVG(night_store_cost_alloc) AS store_cost_per_order,
            AVG(contribution_margin) AS cm_per_order,
            SUM(contribution_margin) AS total_cm,
            100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) AS on_time_pct,
            100.0 * SUM(refund_gmv) / SUM(gmv) AS refund_rate_pct
        FROM delivered_orders_enriched
        WHERE since_launch
        GROUP BY hour_ist, day_night
        ORDER BY hour_ist
    """).df().to_dict("records")

    ue_city_dn = con.execute("""
        SELECT
            city,
            day_night,
            COUNT(*) AS orders,
            SUM(gmv) AS gmv,
            SUM(net_gmv) AS net_gmv,
            AVG(gmv) AS aov,
            AVG(discount) AS avg_discount,
            AVG(delivery_fee) AS avg_delivery_fee,
            AVG(net_revenue) AS net_rev_per_order,
            AVG(rider_cost) AS rider_cost_per_order,
            AVG(packaging_cost) AS packaging_cost_per_order,
            AVG(night_store_cost_alloc) AS store_cost_per_order,
            AVG(cm_before_store) AS cm_before_store_per_order,
            AVG(contribution_margin) AS cm_per_order,
            SUM(contribution_margin) AS total_cm,
            SUM(cm_refund_margin_lost) AS total_cm_refund_margin_lost,
            100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) AS on_time_pct,
            100.0 * SUM(refund_gmv) / SUM(gmv) AS refund_rate_pct
        FROM delivered_orders_enriched
        WHERE since_launch
        GROUP BY city, day_night
        ORDER BY city, day_night DESC
    """).df().to_dict("records")

    ue_city_hour_band = con.execute("""
        SELECT
            city,
            hour_band,
            MIN(hour_ist) AS min_hour,
            COUNT(*) AS orders,
            AVG(contribution_margin) AS cm_per_order,
            SUM(contribution_margin) AS total_cm
        FROM delivered_orders_enriched
        WHERE since_launch
        GROUP BY city, hour_band
        ORDER BY city, min_hour
    """).df().to_dict("records")

    ue_night_by_group = con.execute("""
        SELECT
            experiment_group,
            COUNT(*) AS orders,
            AVG(gmv) AS aov,
            AVG(discount) AS avg_discount,
            AVG(delivery_fee) AS avg_delivery_fee,
            AVG(net_revenue) AS net_rev_per_order,
            AVG(rider_cost) AS rider_cost_per_order,
            AVG(packaging_cost) AS packaging_cost_per_order,
            AVG(night_store_cost_alloc) AS store_cost_per_order,
            AVG(cm_before_store) AS cm_before_store_per_order,
            AVG(contribution_margin) AS cm_per_order,
            SUM(cm_before_store) AS total_cm_before_store,
            SUM(contribution_margin) AS total_cm,
            100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) AS on_time_pct,
            100.0 * SUM(refund_gmv) / SUM(gmv) AS refund_rate_pct
        FROM delivered_orders_enriched
        WHERE since_launch AND is_night
        GROUP BY experiment_group
        ORDER BY experiment_group DESC
    """).df().to_dict("records")

    ue_night_weekly = con.execute("""
        SELECT
            week_num,
            CAST(MIN(week_start) AS VARCHAR) AS week_start,
            COUNT(*) AS orders,
            SUM(gmv) AS gmv,
            AVG(gmv) AS aov,
            AVG(net_revenue) AS net_rev_per_order,
            AVG(night_store_cost_alloc) AS store_cost_per_order,
            AVG(cm_before_store) AS cm_before_store_per_order,
            AVG(contribution_margin) AS cm_per_order,
            SUM(contribution_margin) AS total_cm,
            100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) AS on_time_pct,
            100.0 * SUM(refund_gmv) / SUM(gmv) AS refund_rate_pct
        FROM delivered_orders_enriched
        WHERE since_launch AND is_night
        GROUP BY week_num
        ORDER BY week_num
    """).df().to_dict("records")

    # Promo code economics (night orders)
    ue_night_promo = con.execute("""
        SELECT
            promo_code_clean,
            COUNT(*) AS orders,
            AVG(gmv) AS aov,
            AVG(discount) AS avg_discount,
            AVG(delivery_fee) AS avg_delivery_fee,
            AVG(net_revenue) AS net_rev_per_order,
            AVG(cm_before_store) AS cm_before_store_per_order,
            AVG(contribution_margin) AS cm_per_order
        FROM delivered_orders_enriched
        WHERE since_launch AND is_night
        GROUP BY promo_code_clean
        ORDER BY orders DESC
    """).df().to_dict("records")

    # Breakeven analysis: required orders per store-night & required fee/AOV
    # Fixed store cost = 2300/store-night. Let's compute breakeven orders per store-night at current CM before store
    be_city = con.execute("""
        WITH c AS (
            SELECT
                city,
                COUNT(*) AS orders,
                COUNT(*) / (4.0 * 56.0) AS orders_per_store_night,
                AVG(cm_before_store) AS cm_before_store,
                AVG(cm_before_store) FILTER (WHERE experiment_group = 'control') AS cm_before_store_ctrl,
                AVG(cm_before_store) FILTER (WHERE experiment_group = 'free_delivery') AS cm_before_store_free,
                AVG(gmv) AS aov,
                AVG(discount) AS avg_disc,
                AVG(delivery_fee) AS avg_fee
            FROM delivered_orders_enriched
            WHERE since_launch AND is_night
            GROUP BY city
        )
        SELECT
            *,
            CASE WHEN cm_before_store > 0 THEN 2300.0 / cm_before_store ELSE NULL END AS breakeven_orders_per_sn,
            CASE WHEN cm_before_store_ctrl > 0 THEN 2300.0 / cm_before_store_ctrl ELSE NULL END AS breakeven_orders_per_sn_ctrl,
            -- Additional AOV needed at current orders/sn, fee, discount%
            (65.0 - cm_before_store + 2300.0 / orders_per_store_night) AS _unused,
            (2300.0 / orders_per_store_night - cm_before_store) AS shortfall_per_order,
            (2300.0 / orders_per_store_night - cm_before_store) / (0.22 * (1 - avg_disc / aov)) AS extra_aov_needed
        FROM c
        ORDER BY cm_before_store DESC
    """).df().drop(columns=["_unused"]).to_dict("records")

    results["unit_economics"] = {
        "day_vs_night": ue_day_night,
        "by_hour_band": ue_hour_band,
        "by_hour": ue_hour,
        "by_city_day_night": ue_city_dn,
        "by_city_hour_band": ue_city_hour_band,
        "night_by_experiment_group": ue_night_by_group,
        "night_weekly": ue_night_weekly,
        "night_by_promo": ue_night_promo,
        "breakeven_by_city": be_city,
    }

    # Also compute overall night breakeven orders per store-night & fee lever
    night_overall = [r for r in ue_day_night if r["day_night"] == "Night"][0]
    avg_orders_per_sn = night_overall["orders"] / 896.0
    cm_bs_all = night_overall["cm_before_store_per_order"]
    ctrl_row = [r for r in ue_night_by_group if r["experiment_group"] == "control"][0]
    free_row = [r for r in ue_night_by_group if r["experiment_group"] == "free_delivery"][0]
    results["unit_economics"]["overall_breakeven"] = {
        "current_orders_per_store_night": avg_orders_per_sn,
        "current_store_cost_per_order": 2300.0 / avg_orders_per_sn,
        "cm_before_store_blended": cm_bs_all,
        "breakeven_orders_per_sn_blended": 2300.0 / cm_bs_all if cm_bs_all > 0 else None,
        "cm_before_store_control": ctrl_row["cm_before_store_per_order"],
        "breakeven_orders_per_sn_control": 2300.0 / ctrl_row["cm_before_store_per_order"] if ctrl_row["cm_before_store_per_order"] > 0 else None,
        "cm_before_store_free_delivery": free_row["cm_before_store_per_order"],
        "breakeven_orders_per_sn_free_delivery": 2300.0 / free_row["cm_before_store_per_order"] if free_row["cm_before_store_per_order"] > 0 else None,
        "night_total_cm_control_at_current_store_allocation": ctrl_row["total_cm"],
        "night_total_cm_free_at_current_store_allocation": free_row["total_cm"],
        # At current 32.75 orders/sn, fee needed for breakeven (holding volume fixed)
        "blended_fee_needed_for_breakeven_fixed_vol": night_overall["delivery_fee"] / night_overall["orders"] - night_overall["cm_per_order"],
    }

    # Night repeat rate by city & experiment group & week
    repeat_city = con.execute("""
        WITH cn AS (
            SELECT city, customer_id, COUNT(*) AS n
            FROM delivered_orders_enriched
            WHERE since_launch AND is_night
            GROUP BY city, customer_id
        )
        SELECT city, COUNT(*) AS night_customers,
               SUM(CASE WHEN n >= 2 THEN 1 ELSE 0 END) AS repeat_customers,
               100.0 * AVG(CASE WHEN n >= 2 THEN 1.0 ELSE 0.0 END) AS repeat_rate_pct,
               AVG(n) AS avg_orders_per_night_cust
        FROM cn GROUP BY city ORDER BY repeat_rate_pct DESC
    """).df().to_dict("records")
    repeat_group = con.execute("""
        WITH cn AS (
            SELECT experiment_group, customer_id, COUNT(*) AS n
            FROM delivered_orders_enriched
            WHERE since_launch AND is_night
            GROUP BY experiment_group, customer_id
        )
        SELECT experiment_group, COUNT(*) AS night_customers,
               SUM(CASE WHEN n >= 2 THEN 1 ELSE 0 END) AS repeat_customers,
               100.0 * AVG(CASE WHEN n >= 2 THEN 1.0 ELSE 0.0 END) AS repeat_rate_pct,
               AVG(n) AS avg_orders_per_night_cust
        FROM cn GROUP BY experiment_group ORDER BY experiment_group DESC
    """).df().to_dict("records")
    repeat_day = con.execute("""
        WITH cd AS (
            SELECT customer_id, COUNT(*) AS n
            FROM delivered_orders_enriched
            WHERE since_launch AND NOT is_night
            GROUP BY customer_id
        )
        SELECT COUNT(*) AS day_customers,
               SUM(CASE WHEN n >= 2 THEN 1 ELSE 0 END) AS repeat_customers,
               100.0 * AVG(CASE WHEN n >= 2 THEN 1.0 ELSE 0.0 END) AS repeat_rate_pct,
               AVG(n) AS avg_orders_per_day_cust
        FROM cd
    """).df().to_dict("records")[0]
    results["repeat_rates"] = {
        "night_by_city": repeat_city,
        "night_by_group": repeat_group,
        "day_overall": repeat_day,
    }

    # ------------------------------------------------------------------
    # M4: EXPERIMENT READOUT
    # ------------------------------------------------------------------
    user_df = con.execute("""
        WITH pre AS (
            SELECT
                customer_id,
                COUNT(*) AS pre_orders,
                SUM(gmv) AS pre_gmv,
                AVG(gmv) AS pre_aov,
                SUM(contribution_margin) AS pre_cm
            FROM delivered_orders_enriched
            WHERE NOT since_launch
            GROUP BY customer_id
        ),
        post_night AS (
            SELECT
                customer_id,
                COUNT(*) AS night_orders,
                SUM(gmv) AS night_gmv,
                SUM(net_revenue) AS night_net_rev,
                SUM(cm_before_store) AS night_cm_before_store,
                SUM(contribution_margin) AS night_cm,
                SUM(refund_gmv) AS night_refund_gmv,
                SUM(discount) AS night_discount,
                SUM(delivery_fee) AS night_delivery_fee
            FROM delivered_orders_enriched
            WHERE since_launch AND is_night
            GROUP BY customer_id
        ),
        post_day AS (
            SELECT
                customer_id,
                COUNT(*) AS day_orders,
                SUM(gmv) AS day_gmv,
                SUM(cm_before_store) AS day_cm,
                SUM(contribution_margin) AS day_cm_full
            FROM delivered_orders_enriched
            WHERE since_launch AND NOT is_night
            GROUP BY customer_id
        )
        SELECT
            e.customer_id,
            e.experiment_group,
            c.city,
            CAST(c.signup_date AS VARCHAR) AS signup_date,
            DATE_DIFF('day', c.signup_date, DATE '2026-09-28') AS tenure_days_at_launch,
            COALESCE(p.pre_orders, 0) AS pre_orders,
            COALESCE(p.pre_gmv, 0.0) AS pre_gmv,
            COALESCE(p.pre_cm, 0.0) AS pre_cm,
            COALESCE(pn.night_orders, 0) AS night_orders,
            COALESCE(pn.night_gmv, 0.0) AS night_gmv,
            COALESCE(pn.night_net_rev, 0.0) AS night_net_rev,
            COALESCE(pn.night_cm_before_store, 0.0) AS night_cm_before_store,
            COALESCE(pn.night_cm, 0.0) AS night_cm,
            COALESCE(pn.night_refund_gmv, 0.0) AS night_refund_gmv,
            COALESCE(pn.night_discount, 0.0) AS night_discount,
            COALESCE(pn.night_delivery_fee, 0.0) AS night_delivery_fee,
            COALESCE(pd.day_orders, 0) AS day_orders,
            COALESCE(pd.day_gmv, 0.0) AS day_gmv,
            COALESCE(pd.day_cm, 0.0) AS day_cm
        FROM dim_experiment e
        JOIN dim_customers c ON e.customer_id = c.customer_id
        LEFT JOIN pre p ON e.customer_id = p.customer_id
        LEFT JOIN post_night pn ON e.customer_id = pn.customer_id
        LEFT JOIN post_day pd ON e.customer_id = pd.customer_id
    """).df()

    user_df["converted_night"] = (user_df["night_orders"] > 0).astype(int)
    user_df["repeat_night_user"] = (user_df["night_orders"] >= 2).astype(int)
    user_df["total_post_orders"] = user_df["night_orders"] + user_df["day_orders"]
    user_df["total_post_gmv"] = user_df["night_gmv"] + user_df["day_gmv"]
    user_df["total_post_cm_before_store"] = user_df["night_cm_before_store"] + user_df["day_cm"]
    user_df["total_post_cm"] = user_df["night_cm"] + user_df["day_cm"]

    treat = user_df[user_df["experiment_group"] == "free_delivery"]
    ctrl = user_df[user_df["experiment_group"] == "control"]

    # SRM check (expected 50/50)
    chi2_srm, p_srm = stats.chisquare([len(treat), len(ctrl)])
    # City distribution chi-square
    ct_city = pd.crosstab(user_df["city"], user_df["experiment_group"])
    chi2_city, p_city, _, _ = stats.chi2_contingency(ct_city)

    # Pre-launch covariate balance checks
    balance_checks = [
        welch_diff(treat["pre_orders"].values, ctrl["pre_orders"].values, "Pre-launch orders per user (W1–W8)"),
        welch_diff(treat["pre_gmv"].values, ctrl["pre_gmv"].values, "Pre-launch GMV per user (W1–W8)"),
        welch_diff(treat["pre_cm"].values, ctrl["pre_cm"].values, "Pre-launch CM per user (W1–W8)"),
        welch_diff(treat["tenure_days_at_launch"].values, ctrl["tenure_days_at_launch"].values, "Account tenure at launch (days)"),
    ]

    # Primary & Secondary ITT Effects (assigned user level)
    itt_metrics = [
        prop_diff(int(treat["converted_night"].sum()), len(treat), int(ctrl["converted_night"].sum()), len(ctrl), "Night conversion rate (≥1 night order)"),
        prop_diff(int(treat["repeat_night_user"].sum()), len(treat), int(ctrl["repeat_night_user"].sum()), len(ctrl), "Night repeat user rate (≥2 night orders among all assigned)"),
        welch_diff(treat["night_orders"].values, ctrl["night_orders"].values, "Night orders per assigned user"),
        welch_diff(treat["night_gmv"].values, ctrl["night_gmv"].values, "Night GMV per assigned user (INR)"),
        welch_diff(treat["night_net_rev"].values, ctrl["night_net_rev"].values, "Night net revenue per assigned user (INR)"),
        welch_diff(treat["night_cm_before_store"].values, ctrl["night_cm_before_store"].values, "Night CM before store cost per assigned user (INR)"),
        welch_diff(treat["night_cm"].values, ctrl["night_cm"].values, "Night CM (incl. allocated store cost) per assigned user (INR)"),
        welch_diff(treat["day_orders"].values, ctrl["day_orders"].values, "Day orders per assigned user (since launch)"),
        welch_diff(treat["day_cm"].values, ctrl["day_cm"].values, "Day CM per assigned user (since launch)"),
        welch_diff(treat["total_post_orders"].values, ctrl["total_post_orders"].values, "Total orders per assigned user (day+night)"),
        welch_diff(treat["total_post_gmv"].values, ctrl["total_post_gmv"].values, "Total GMV per assigned user (day+night, INR)"),
        welch_diff(treat["total_post_cm_before_store"].values, ctrl["total_post_cm_before_store"].values, "Total CM before store cost per assigned user (INR)"),
        welch_diff(treat["total_post_cm"].values, ctrl["total_post_cm"].values, "Total CM (incl. store cost) per assigned user (INR)"),
    ]

    # Conditional metrics (frequency among night buyers, repeat rate among night buyers, order-level AOV & CM)
    treat_nb = treat[treat["night_orders"] > 0]
    ctrl_nb = ctrl[ctrl["night_orders"] > 0]
    conditional_metrics = [
        welch_diff(treat_nb["night_orders"].values, ctrl_nb["night_orders"].values, "Night orders per night buyer (frequency)"),
        prop_diff(int((treat_nb["night_orders"] >= 2).sum()), len(treat_nb), int((ctrl_nb["night_orders"] >= 2).sum()), len(ctrl_nb), "Night repeat rate among night buyers (≥2 orders)"),
    ]

    # Order-level AOV, discount, CM comparison (night orders)
    night_orders_df = con.execute("""
        SELECT experiment_group, city, week_num, gmv, discount, delivery_fee, net_revenue,
               cm_before_store, contribution_margin, refund_gmv, is_on_time
        FROM delivered_orders_enriched
        WHERE since_launch AND is_night
    """).df()
    nt_o = night_orders_df[night_orders_df["experiment_group"] == "free_delivery"]
    nc_o = night_orders_df[night_orders_df["experiment_group"] == "control"]
    order_level_metrics = [
        welch_diff(nt_o["gmv"].values, nc_o["gmv"].values, "Night AOV (GMV per night order, INR)"),
        welch_diff(nt_o["discount"].values, nc_o["discount"].values, "Discount per night order (INR)"),
        welch_diff(nt_o["net_revenue"].values, nc_o["net_revenue"].values, "Net revenue per night order (INR)"),
        welch_diff(nt_o["cm_before_store"].values, nc_o["cm_before_store"].values, "CM before store cost per night order (INR)"),
        welch_diff(nt_o["contribution_margin"].values, nc_o["contribution_margin"].values, "CM (incl. store cost) per night order (INR)"),
    ]

    # Total incremental P&L impact (free_delivery vs control scaled to equal user count)
    n_t, n_c = len(treat), len(ctrl)
    inc_night_orders_per_user = float(treat["night_orders"].mean() - ctrl["night_orders"].mean())
    inc_night_cm_bs_per_user = float(treat["night_cm_before_store"].mean() - ctrl["night_cm_before_store"].mean())
    inc_total_cm_bs_per_user = float(treat["total_post_cm_before_store"].mean() - ctrl["total_post_cm_before_store"].mean())

    # Novelty effect check: week-by-week lift (W9..W16)
    wk_exp = con.execute("""
        SELECT
            o.week_num,
            CAST(MIN(o.week_start) AS VARCHAR) AS week_start,
            e.experiment_group,
            COUNT(o.order_id) AS night_orders,
            COUNT(DISTINCT o.customer_id) AS night_buyers,
            AVG(o.gmv) AS aov,
            AVG(o.cm_before_store) AS cm_before_store_per_order,
            SUM(o.cm_before_store) AS total_cm_before_store
        FROM delivered_orders_enriched o
        JOIN dim_experiment e ON o.customer_id = e.customer_id
        WHERE o.since_launch AND o.is_night
        GROUP BY o.week_num, e.experiment_group
        ORDER BY o.week_num, e.experiment_group DESC
    """).df()
    novelty_rows = []
    for wk in sorted(wk_exp["week_num"].unique()):
        rt = wk_exp[(wk_exp["week_num"] == wk) & (wk_exp["experiment_group"] == "free_delivery")].iloc[0]
        rc = wk_exp[(wk_exp["week_num"] == wk) & (wk_exp["experiment_group"] == "control")].iloc[0]
        opu_t = rt["night_orders"] / n_t
        opu_c = rc["night_orders"] / n_c
        lift = (opu_t / opu_c - 1.0) * 100.0
        # Standard error on ratio diff / delta approximation for per-user weekly orders
        user_wk = con.execute(f"""
            SELECT e.experiment_group, COUNT(o.order_id) AS n
            FROM dim_experiment e
            LEFT JOIN delivered_orders_enriched o
              ON e.customer_id = o.customer_id
             AND o.since_launch AND o.is_night AND o.week_num = {wk}
            GROUP BY e.customer_id, e.experiment_group
        """).df()
        ut = user_wk[user_wk["experiment_group"] == "free_delivery"]["n"].values
        uc = user_wk[user_wk["experiment_group"] == "control"]["n"].values
        wd = welch_diff(ut, uc, f"W{wk}")
        novelty_rows.append({
            "week_num": int(wk),
            "week_start": rt["week_start"],
            "free_orders": int(rt["night_orders"]),
            "ctrl_orders": int(rc["night_orders"]),
            "free_orders_per_user": float(opu_t),
            "ctrl_orders_per_user": float(opu_c),
            "lift_pct": float(lift),
            "diff_ci_low": wd["ci_95_low"],
            "diff_ci_high": wd["ci_95_high"],
            "p_value": wd["p_value"],
            "free_cm_bs_per_order": float(rt["cm_before_store_per_order"]),
            "ctrl_cm_bs_per_order": float(rc["cm_before_store_per_order"]),
        })

    # OLS trend test on weekly lift % (slope over week_num)
    wks_arr = np.array([r["week_num"] for r in novelty_rows], dtype=float)
    lifts_arr = np.array([r["lift_pct"] for r in novelty_rows], dtype=float)
    slope, intercept, r_val, p_trend, std_err = stats.linregress(wks_arr, lifts_arr)

    # First 4 weeks (W9-12) vs Last 4 weeks (W13-16)
    early_lift_avg = float(np.mean(lifts_arr[:4]))
    late_lift_avg = float(np.mean(lifts_arr[4:]))

    # City heterogeneity of experiment
    city_exp_rows = []
    for city in sorted(user_df["city"].unique()):
        ct = treat[treat["city"] == city]
        cc = ctrl[ctrl["city"] == city]
        wd_ord = welch_diff(ct["night_orders"].values, cc["night_orders"].values, f"{city} night orders/user")
        wd_cm = welch_diff(ct["night_cm_before_store"].values, cc["night_cm_before_store"].values, f"{city} night CM bs/user")
        pd_conv = prop_diff(int(ct["converted_night"].sum()), len(ct), int(cc["converted_night"].sum()), len(cc), f"{city} conversion")
        city_exp_rows.append({
            "city": city,
            "n_free": len(ct),
            "n_ctrl": len(cc),
            "free_orders_per_user": wd_ord["treatment_mean"],
            "ctrl_orders_per_user": wd_ord["control_mean"],
            "orders_lift_pct": wd_ord["lift_pct"],
            "orders_p_value": wd_ord["p_value"],
            "free_conv_pct": pd_conv["treatment_rate"] * 100.0,
            "ctrl_conv_pct": pd_conv["control_rate"] * 100.0,
            "cm_bs_diff_per_user": wd_cm["diff"],
            "cm_bs_p_value": wd_cm["p_value"],
        })

    # Bootstrap CI on % lift of night orders per assigned user (2000 resamples)
    rng = np.random.default_rng(42)
    t_vals = treat["night_orders"].values
    c_vals = ctrl["night_orders"].values
    boot_lifts = []
    for _ in range(2000):
        mt = np.mean(rng.choice(t_vals, size=len(t_vals), replace=True))
        mc = np.mean(rng.choice(c_vals, size=len(c_vals), replace=True))
        boot_lifts.append((mt / mc - 1.0) * 100.0)
    boot_lo, boot_hi = float(np.percentile(boot_lifts, 2.5)), float(np.percentile(boot_lifts, 97.5))

    results["experiment"] = {
        "assignment_counts": {"free_delivery": int(n_t), "control": int(n_c), "total": int(n_t + n_c)},
        "srm_check": {"chi2": float(chi2_srm), "p_value": float(p_srm), "pass_005": bool(p_srm >= 0.05)},
        "city_balance_chi2": {"chi2": float(chi2_city), "p_value": float(p_city), "pass_005": bool(p_city >= 0.05), "table": ct_city.to_dict()},
        "covariate_balance": balance_checks,
        "itt_metrics": itt_metrics,
        "conditional_metrics": conditional_metrics,
        "order_level_metrics": order_level_metrics,
        "bootstrap_night_order_lift_95_ci": {"low_pct": boot_lo, "high_pct": boot_hi},
        "incremental_economics": {
            "inc_night_orders_per_user": inc_night_orders_per_user,
            "inc_night_cm_before_store_per_user": inc_night_cm_bs_per_user,
            "inc_total_cm_before_store_per_user": inc_total_cm_bs_per_user,
            "inc_night_orders_at_free_group_size": inc_night_orders_per_user * n_t,
            "inc_night_cm_bs_at_free_group_size": inc_night_cm_bs_per_user * n_t,
            "est_if_all_42k_free_vs_control_night_cm_bs": inc_night_cm_bs_per_user * 42000,
            "est_if_all_42k_free_vs_control_total_cm_bs": inc_total_cm_bs_per_user * 42000,
        },
        "novelty_effect": {
            "weekly": novelty_rows,
            "trend_slope_pp_per_week": float(slope),
            "trend_r_squared": float(r_val ** 2),
            "trend_p_value": float(p_trend),
            "w9_w12_avg_lift_pct": early_lift_avg,
            "w13_w16_avg_lift_pct": late_lift_avg,
        },
        "by_city": city_exp_rows,
    }

    # ------------------------------------------------------------------
    # BONUS 1: DO NIGHT USERS ORDER MORE DURING THE DAY TOO? (Halo Effect)
    # ------------------------------------------------------------------
    user_df["is_night_user"] = user_df["night_orders"] > 0
    user_df["day_delta"] = user_df["day_orders"] - user_df["pre_orders"]
    user_df["day_gmv_delta"] = user_df["day_gmv"] - user_df["pre_gmv"]
    nu = user_df[user_df["is_night_user"]]
    nnu = user_df[~user_df["is_night_user"]]

    halo_raw_post = welch_diff(nu["day_orders"].values, nnu["day_orders"].values, "Post-launch day orders (night vs non-night users)")
    halo_pre_diff = welch_diff(nu["pre_orders"].values, nnu["pre_orders"].values, "Pre-launch day orders (night vs non-night users)")
    halo_did = welch_diff(nu["day_delta"].values, nnu["day_delta"].values, "DiD: (Post − Pre) day orders (night vs non-night users)")
    halo_gmv_did = welch_diff(nu["day_gmv_delta"].values, nnu["day_gmv_delta"].values, "DiD: (Post − Pre) day GMV (night vs non-night users)")

    # Clean causal halo check: ITT of free_delivery (exogenous night orders nudge!) on day orders
    halo_itt_day = welch_diff(treat["day_orders"].values, ctrl["day_orders"].values, "Causal ITT: Day orders (free_delivery vs control)")
    # Within heavy-night users (>=2 night orders) vs 1 night order vs 0 night orders
    tier_stats = []
    for label, mask in [
        ("0 night orders", user_df["night_orders"] == 0),
        ("1 night order", user_df["night_orders"] == 1),
        ("2+ night orders", user_df["night_orders"] >= 2),
    ]:
        sub = user_df[mask]
        tier_stats.append({
            "segment": label,
            "users": int(len(sub)),
            "pre_day_orders": float(sub["pre_orders"].mean()),
            "post_day_orders": float(sub["day_orders"].mean()),
            "delta_day_orders": float(sub["day_delta"].mean()),
            "delta_pct": float(100.0 * sub["day_delta"].mean() / sub["pre_orders"].mean()) if sub["pre_orders"].mean() > 0 else None,
            "pre_day_gmv": float(sub["pre_gmv"].mean()),
            "post_day_gmv": float(sub["day_gmv"].mean()),
        })

    # Pre-launch controlled regression (post_day_orders ~ is_night_user + pre_orders)
    import statsmodels.api as sm
    X_reg = sm.add_constant(user_df[["is_night_user", "pre_orders"]].astype(float))
    model_halo = sm.OLS(user_df["day_orders"].values, X_reg).fit(cov_type="HC3")

    results["bonus_daytime_halo"] = {
        "night_users_count": int(len(nu)),
        "non_night_users_count": int(len(nnu)),
        "raw_post_comparison": halo_raw_post,
        "pre_launch_baseline": halo_pre_diff,
        "did_day_orders": halo_did,
        "did_day_gmv": halo_gmv_did,
        "causal_itt_day_orders": halo_itt_day,
        "by_night_tier": tier_stats,
        "ols_controlled_coef": float(model_halo.params["is_night_user"]),
        "ols_controlled_se": float(model_halo.bse["is_night_user"]),
        "ols_controlled_p": float(model_halo.pvalues["is_night_user"]),
        "ols_pre_orders_coef": float(model_halo.params["pre_orders"]),
    }

    # ------------------------------------------------------------------
    # BONUS 2: 4-WEEK NIGHT DEMAND FORECAST (2026-11-23 to 2026-12-20)
    # ------------------------------------------------------------------
    daily_night = con.execute("""
        SELECT
            CAST(order_date_ist AS VARCHAR) AS date,
            COUNT(*) AS night_orders,
            SUM(gmv) AS night_gmv,
            SUM(CASE WHEN experiment_group = 'free_delivery' THEN 1 ELSE 0 END) AS free_orders,
            SUM(CASE WHEN experiment_group = 'control' THEN 1 ELSE 0 END) AS ctrl_orders
        FROM delivered_orders_enriched
        WHERE since_launch AND is_night
        GROUP BY order_date_ist
        ORDER BY order_date_ist
    """).df()
    daily_night["dt"] = pd.to_datetime(daily_night["date"])
    y = daily_night.set_index("dt")["night_orders"].asfreq("D").astype(float)

    # Backtest on last 14 days (train on first 42 days)
    train_y, test_y = y.iloc[:42], y.iloc[42:]
    bt_hw = ExponentialSmoothing(train_y, trend="add", seasonal="add", seasonal_periods=7, initialization_method="estimated").fit(optimized=True)
    bt_pred = bt_hw.forecast(14)
    mape_14d = float(np.mean(np.abs((test_y.values - bt_pred.values) / test_y.values)) * 100.0)
    rmse_14d = float(np.sqrt(np.mean((test_y.values - bt_pred.values) ** 2)))
    bt_naive = np.tile(train_y.iloc[-7:].values, 2)
    mape_naive = float(np.mean(np.abs((test_y.values - bt_naive) / test_y.values)) * 100.0)

    # Fit full Holt-Winters additive trend + weekly seasonality on all 56 nights
    hw_full = ExponentialSmoothing(y, trend="add", seasonal="add", seasonal_periods=7, initialization_method="estimated").fit(optimized=True)
    fc_vals = hw_full.forecast(28)
    resid_std = float(np.std(hw_full.resid, ddof=1))
    # Growing uncertainty band across forecast horizon
    h = np.arange(1, 29)
    # Approximate prediction interval scaling conservatively with sqrt(1 + 0.03 * (h-1))
    se_h = resid_std * np.sqrt(1.0 + 0.03 * (h - 1))
    fc_low_95 = np.maximum(0.0, fc_vals.values - 1.96 * se_h)
    fc_high_95 = fc_vals.values + 1.96 * se_h
    fc_low_80 = np.maximum(0.0, fc_vals.values - 1.2816 * se_h)
    fc_high_80 = fc_vals.values + 1.2816 * se_h

    # Check linear daily trend over the 56 nights
    t_idx = np.arange(len(y), dtype=float)
    sl_d, int_d, r_d, p_d, _ = stats.linregress(t_idx, y.values)

    fc_records = []
    for i, (dt_f, val) in enumerate(zip(fc_vals.index, fc_vals.values)):
        wk_fc = 17 + (i // 7)
        fc_records.append({
            "date": dt_f.strftime("%Y-%m-%d"),
            "week_num": int(wk_fc),
            "forecast_orders": float(val),
            "low_80": float(fc_low_80[i]),
            "high_80": float(fc_high_80[i]),
            "low_95": float(fc_low_95[i]),
            "high_95": float(fc_high_95[i]),
        })

    fc_df = pd.DataFrame(fc_records)
    weekly_fc = fc_df.groupby("week_num").agg(
        week_start=("date", "min"),
        week_end=("date", "max"),
        forecast_orders=("forecast_orders", "sum"),
        low_95=("low_95", "sum"),
        high_95=("high_95", "sum"),
    ).reset_index()
    # Adjust weekly sum CI conservatively (sqrt(7) vs sum of stds)
    w_rows = []
    for _, row in weekly_fc.iterrows():
        wk_se = resid_std * np.sqrt(7)
        val = float(row["forecast_orders"])
        w_rows.append({
            "week_num": int(row["week_num"]),
            "week_start": row["week_start"],
            "week_end": row["week_end"],
            "forecast_orders": val,
            "forecast_orders_per_store_night": val / (16 * 7),
            "low_95": max(0.0, val - 1.96 * wk_se),
            "high_95": val + 1.96 * wk_se,
        })

    # City-level 4-week forecast (proportional share from last 4 weeks)
    city_shares = con.execute("""
        SELECT city, COUNT(*) * 1.0 / (SELECT COUNT(*) FROM delivered_orders_enriched WHERE since_launch AND is_night AND week_num >= 13) AS share
        FROM delivered_orders_enriched
        WHERE since_launch AND is_night AND week_num >= 13
        GROUP BY city ORDER BY share DESC
    """).df().to_dict("records")

    results["bonus_forecast"] = {
        "model": "Holt-Winters Additive Trend + 7-day Seasonality (ExponentialSmoothing)",
        "history_daily": daily_night.drop(columns=["dt"]).to_dict("records"),
        "forecast_daily": fc_records,
        "forecast_weekly": w_rows,
        "backtest_14d": {
            "hw_mape_pct": mape_14d,
            "hw_rmse": rmse_14d,
            "seasonal_naive_mape_pct": mape_naive,
        },
        "linear_trend": {
            "daily_slope_orders": float(sl_d),
            "weekly_slope_orders": float(sl_d * 7.0),
            "r_squared": float(r_d ** 2),
            "p_value": float(p_d),
        },
        "total_forecast_4wk_orders": float(fc_df["forecast_orders"].sum()),
        "avg_recent_4wk_orders": float(y.iloc[-28:].sum()),
        "residual_std": resid_std,
        "city_shares_last_4wk": city_shares,
    }

    # Weekly overall trend (all 16 weeks) for charts/dashboard context
    weekly_all = con.execute("""
        SELECT
            week_num,
            CAST(MIN(week_start) AS VARCHAR) AS week_start,
            day_night,
            COUNT(*) AS orders,
            SUM(gmv) AS gmv,
            SUM(net_gmv) AS net_gmv,
            AVG(gmv) AS aov,
            AVG(contribution_margin) AS cm_per_order,
            SUM(contribution_margin) AS total_cm,
            100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) AS on_time_pct,
            100.0 * SUM(refund_gmv) / SUM(gmv) AS refund_rate_pct
        FROM delivered_orders_enriched
        GROUP BY week_num, day_night
        ORDER BY week_num, day_night DESC
    """).df().to_dict("records")
    results["weekly_all_16w"] = weekly_all

    # Save JSON
    out_json = OUT_DIR / "results.json"
    out_json.write_text(json.dumps(_round_dict(results), indent=2), encoding="utf-8")
    print(f"[OK] Wrote {out_json}")

    # Write clean answer_table.md for Q1-Q12
    q_labels = {
        "Q1": ("How many delivered orders are there after cleaning (all 16 weeks)?", "316,981 delivered orders"),
        "Q2": ("Net GMV (GMV minus refunds) by city since launch, ranked.", None),
        "Q3": ("Share of orders since launch that are night orders (%).", None),
        "Q4": ("Average order value (GMV) of night and day orders since launch.", None),
        "Q5": ("On-time % (delivered within promised minutes) for night and day orders since launch.", None),
        "Q6": ("Contribution margin per order for night and day orders since launch (incl. store-nights with no orders).", None),
        "Q7": ("Which city has the most negative contribution margin per night order?", None),
        "Q8": ("Night repeat rate: % of customers with >=1 night order since launch who placed >=2.", None),
        "Q9": ("Refund rate (refunded GMV as % of GMV) for night and day orders since launch.", None),
        "Q10": ("How many duplicate order rows did you remove?", None),
        "Q11": ("How many raw rows have timestamps stamped in UTC?", None),
        "Q12": ("Experiment: night orders per assigned user in free_delivery vs control, and % lift.", None),
    }

    q2r = sql_q["Q2"]["rows"]
    q3r = sql_q["Q3"]["rows"][0]
    q4r = {r["day_night"]: r for r in sql_q["Q4"]["rows"]}
    q5r = {r["day_night"]: r for r in sql_q["Q5"]["rows"]}
    q6r = {r["day_night"]: r for r in sql_q["Q6"]["rows"]}
    q7r = sql_q["Q7"]["rows"]
    q8r = sql_q["Q8"]["rows"][0]
    q9r = {r["day_night"]: r for r in sql_q["Q9"]["rows"]}
    q10r = sql_q["Q10"]["rows"][0]
    q11r = sql_q["Q11"]["rows"][0]
    q12r = {r["experiment_group"]: r for r in sql_q["Q12"]["rows"]}

    ans_summary = {
        "Q1": f"**{sql_q['Q1']['rows'][0]['delivered_orders_all_16_weeks']:,}** delivered orders",
        "Q2": "; ".join([f"{r['city_rank']}. {r['city']} (₹{r['net_gmv']:,.2f})" for r in q2r]),
        "Q3": f"**{q3r['night_order_share_pct']:.2f}%** ({q3r['night_orders']:,} / {q3r['total_orders_since_launch']:,})",
        "Q4": f"Night: **₹{q4r['Night']['aov_gmv']:,.2f}** · Day: **₹{q4r['Day']['aov_gmv']:,.2f}**",
        "Q5": f"Night: **{q5r['Night']['on_time_pct']:.2f}%** · Day: **{q5r['Day']['on_time_pct']:.2f}%**",
        "Q6": f"Night: **₹{q6r['Night']['contribution_margin_per_order']:,.2f}** · Day: **₹{q6r['Day']['contribution_margin_per_order']:,.2f}**",
        "Q7": f"**{q7r[0]['city']}** (₹{q7r[0]['contribution_margin_per_order']:,.2f}/order; full rank: " + ", ".join([f"{r['city']} ₹{r['contribution_margin_per_order']:,.2f}" for r in q7r]) + ")",
        "Q8": f"**{q8r['night_repeat_rate_pct']:.2f}%** ({q8r['repeat_night_customers']:,} / {q8r['night_customers']:,} night customers)",
        "Q9": f"Night: **{q9r['Night']['refund_rate_gmv_pct']:.2f}%** · Day: **{q9r['Day']['refund_rate_gmv_pct']:.2f}%**",
        "Q10": f"**{q10r['duplicates_removed_total']:,}** rows ({q10r['exact_raw_duplicates']:,} exact raw + {q10r['cross_system_or_spelling_duplicates']:,} cross-system/city-spelling duplicates)",
        "Q11": f"**{q11r['utc_rows_z_suffix']:,}** raw rows ({q11r['utc_share_pct']:.2f}%, all `legacy_pos`)",
        "Q12": f"Free delivery: **{q12r['free_delivery']['night_orders_per_assigned_user']:.4f}** · Control: **{q12r['control']['night_orders_per_assigned_user']:.4f}** · Lift: **+{q12r['free_delivery']['lift_pct_free_vs_control']:.2f}%**",
    }

    md_lines = [
        "# Zippto Night Owl — Answer Table (Q1–Q12)\n",
        "All answers computed on cleaned, delivered orders in DuckDB (`data_clean/zippto.duckdb`). ",
        "Night = `00:00–03:59:59 IST`. Since launch = `>= 2026-09-28 00:00:00 IST`. ",
        "Refunds attributed to original order timestamp via `order_id` (`-R` suffix stripped).\n",
        "| # | Question | Answer | SQL Query Reference |",
        "|---|---|---|---|",
    ]
    for qid in [f"Q{i}" for i in range(1, 13)]:
        md_lines.append(f"| {qid} | {q_labels[qid][0]} | {ans_summary[qid]} | `sql/02_business_questions.sql` (`-- {qid}`) |")
    md_lines.append("\n## Full SQL Queries\n")
    for qid in [f"Q{i}" for i in range(1, 13)]:
        md_lines.append(f"### {qid}: {q_labels[qid][0]}\n")
        md_lines.append(f"**Answer:** {ans_summary[qid]}\n")
        md_lines.append("```sql\n" + sql_q[qid]["sql"] + "\n```\n")

    (OUT_DIR / "answer_table.md").write_text("\n".join(md_lines), encoding="utf-8")
    print(f"[OK] Wrote {OUT_DIR / 'answer_table.md'}")

    # Print key findings summary to console
    print("\n" + "=" * 72)
    print("KEY ANSWERS (Q1 - Q12)")
    print("=" * 72)
    for qid in [f"Q{i}" for i in range(1, 13)]:
        print(f"{qid}: {ans_summary[qid].replace('**', '')}")

    print("\n" + "=" * 72)
    print("EXPERIMENT HIGHLIGHTS")
    print("=" * 72)
    print(f"SRM chi2={chi2_srm:.4f}, p={p_srm:.4f}")
    print(f"City balance chi2={chi2_city:.4f}, p={p_city:.4f}")
    for m in itt_metrics[:7]:
        print(f"  {m['metric']}: T={m['treatment_mean' if 'treatment_mean' in m else 'treatment_rate']:.4f}, C={m['control_mean' if 'control_mean' in m else 'control_rate']:.4f}, lift={m['lift_pct']:+.2f}%, p={m['p_value']:.4g}")
    print(f"Bootstrap 95% CI on night orders/user lift: [{boot_lo:+.2f}%, {boot_hi:+.2f}%]")
    print(f"Novelty trend slope: {slope:+.2f} pp/wk, R2={r_val**2:.3f}, p={p_trend:.4f}")
    print(f"W9-12 avg lift: {early_lift_avg:+.2f}% | W13-16 avg lift: {late_lift_avg:+.2f}%")

    print("\n" + "=" * 72)
    print("BONUS: DAYTIME HALO & 4-WEEK FORECAST")
    print("=" * 72)
    print(f"Raw post day orders diff (night vs non-night users): {halo_raw_post['diff']:+.3f} (p={halo_raw_post['p_value']:.4g})")
    print(f"Pre-launch day orders diff (selection bias check!): {halo_pre_diff['diff']:+.3f} (p={halo_pre_diff['p_value']:.4g})")
    print(f"DiD day orders (Post-Pre delta): {halo_did['diff']:+.3f} (p={halo_did['p_value']:.4g})")
    print(f"Causal ITT day orders (free_delivery vs control): {halo_itt_day['diff']:+.3f} (p={halo_itt_day['p_value']:.4g})")
    print(f"4-week forecast (W17-W20): {fc_df['forecast_orders'].sum():,.0f} orders vs last 4wk actual {y.iloc[-28:].sum():,.0f}")
    print(f"14d backtest MAPE: HW={mape_14d:.2f}% vs Seasonal Naive={mape_naive:.2f}%")
    print(f"Daily linear trend slope: {sl_d:+.2f} orders/day (p={p_d:.4g})")

    con.close()


if __name__ == "__main__":
    main()
