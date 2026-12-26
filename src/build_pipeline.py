"""Build cleaned DuckDB database, export Parquet tables, and cross-validate ETL."""
from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SQL_PATH = ROOT / "sql" / "01_clean_and_model.sql"
CLEAN_DIR = ROOT / "data_clean"
DB_PATH = CLEAN_DIR / "zippto.duckdb"


def main() -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()

    con = duckdb.connect(str(DB_PATH))
    sql_text = SQL_PATH.read_text(encoding="utf-8")
    con.execute(sql_text)

    # Cross-validate DuckDB UTC->IST conversion against pandas tz_convert('Asia/Kolkata')
    sample_check = con.execute("""
        SELECT created_at_raw, created_at_ist
        FROM orders_normalized
        WHERE is_utc_source
    """).df()
    pd_ist = (
        pd.to_datetime(sample_check["created_at_raw"], utc=True)
        .dt.tz_convert("Asia/Kolkata")
        .dt.tz_localize(None)
    )
    mismatches = int((pd_ist != pd.to_datetime(sample_check["created_at_ist"])).sum())
    assert mismatches == 0, f"UTC->IST mismatch count: {mismatches}"
    print(f"[OK] Verified UTC->IST conversion across {len(sample_check):,} legacy_pos rows (0 mismatches).")

    # Export clean analytical tables to Parquet for fast dashboard & notebook loading
    exports = {
        "delivered_orders_enriched": "delivered_orders.parquet",
        "orders_clean": "orders_clean.parquet",
        "store_night_spine": "store_night_spine.parquet",
        "dim_customers": "dim_customers.parquet",
        "dim_stores": "dim_stores.parquet",
        "dim_experiment": "dim_experiment.parquet",
        "cost_rider_by_hour": "cost_rider_by_hour.parquet",
    }
    for tbl, fname in exports.items():
        out = CLEAN_DIR / fname
        con.execute(f"COPY {tbl} TO '{out.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)")
        cnt = con.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
        print(f"[OK] Exported {tbl:28s} -> {fname:30s} ({cnt:,} rows)")

    # Print quick sanity summary
    summary = con.execute("""
        SELECT
            (SELECT COUNT(*) FROM raw_orders) AS raw_rows,
            (SELECT COUNT(*) FROM orders_deduped) AS after_dedup,
            (SELECT COUNT(*) FROM orders_clean) AS after_test_removal,
            (SELECT COUNT(*) FROM delivered_orders_enriched) AS delivered_all,
            (SELECT COUNT(*) FROM delivered_orders_enriched WHERE since_launch) AS delivered_since_launch,
            (SELECT COUNT(*) FROM delivered_orders_enriched WHERE since_launch AND is_night) AS night_delivered,
            (SELECT COUNT(*) FROM store_night_spine) AS store_nights,
            (SELECT SUM(is_zero_order_store_night) FROM store_night_spine) AS zero_order_store_nights,
            (SELECT SUM(store_night_cost) FROM store_night_spine) AS total_store_cost,
            (SELECT SUM(night_store_cost_alloc) FROM delivered_orders_enriched) AS allocated_store_cost
    """).df()
    print("\n=== PIPELINE SANITY SUMMARY ===")
    print(summary.T.to_string())

    # Assert exact store cost conservation
    tot_sc = float(summary["total_store_cost"].iloc[0])
    alloc_sc = float(summary["allocated_store_cost"].iloc[0])
    assert abs(tot_sc - alloc_sc) < 1e-6, f"Store cost mismatch: {tot_sc} vs {alloc_sc}"
    print(f"\n[OK] Store night cost conserved exactly: INR {tot_sc:,.2f}")

    # Verify M1 city normalization mapping & foreign key integrity
    city_audit = con.execute("""
        SELECT city_raw, city AS city_clean, COUNT(*) AS raw_rows
        FROM orders_normalized
        GROUP BY city_raw, city
        ORDER BY city_clean, raw_rows DESC
    """).df()
    print("\n=== CITY NORMALIZATION ===")
    print(city_audit.to_string(index=False))

    fk_check = con.execute("""
        SELECT
            SUM(CASE WHEN o.city <> c.city THEN 1 ELSE 0 END) AS cust_city_mismatch,
            SUM(CASE WHEN o.city <> s.city THEN 1 ELSE 0 END) AS store_city_mismatch,
            SUM(CASE WHEN o.city <> r.city THEN 1 ELSE 0 END) AS rider_city_mismatch
        FROM delivered_orders_enriched o
        JOIN dim_customers c ON o.customer_id = c.customer_id
        JOIN dim_stores s ON o.store_id = s.store_id
        JOIN dim_riders r ON o.rider_id = r.rider_id
    """).df()
    print("\n=== FK CITY INTEGRITY (CLEAN) ===")
    print(fk_check.to_string(index=False))

    con.close()


if __name__ == "__main__":
    main()
