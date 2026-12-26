# Zippto Night Owl — Data Analyst Case Study

**CFO vs. Growth Debate:** Zippto launched midnight–4 AM grocery delivery across 4 cities (Bengaluru, Mumbai, Gurugram, Hyderabad) 8 weeks ago, waiving the ₹25 delivery fee for a random half of its 42,000 users. CFO says nights burn cash. Growth says they build a habit. **We settle it with data.**

---

## Executive Recommendation: **RESTRUCTURE & KEEP**

Neither killing Nights nor keeping the free-delivery subsidy is optimal.
- **82.1% of the 8-week night loss (−₹518.5k of −₹631.5k)** comes from the **free-delivery** cohort, whose order lift decayed from **+36.6% in W9 to −0.03% in W16** (`p = 0.994`) with **zero first-time conversion lift** (`p = 0.38`).
- At the **₹25 control fee**, every night order earns **₹61.99 variable CM** before fixed dark-store cost (`₹2,300/store-night`). Breakeven is **37.2 orders/store-night**.
  - **Bengaluru (45.0 o/sn)** and **Mumbai (40.1 o/sn)** already exceed breakeven.
  - **Gurugram (23.4 o/sn)** and **Hyderabad (22.6 o/sn)** sit 38% below breakeven, driving **83.8% of total night losses**.
- **Action Plan:** (1) End free delivery (restore ₹25 fee), (2) keep 4 night stores each in Bengaluru & Mumbai, (3) consolidate Gurugram & Hyderabad from 4 → 2 night hubs, (4) gate `NIGHT15` promo (avg ₹59.82 discount) to baskets ≥ ₹550.
- **Projected 8-week swing:** from **−₹631,513 (−₹4.10M/yr)** to **+₹144,945 to +₹272,992 (+₹0.94M to +₹1.77M/yr)**.

---

## Deliverables Included in This Repository

| Deliverable | File | Description |
|---|---|---|
| **M6 CFO Memo (1 Page PDF)** | [`outputs/zippto_cfo_memo.pdf`](outputs/zippto_cfo_memo.pdf) | Crisp 1-page decision memo with 3 pieces of evidence, P&L scenarios & risks |
| **Full Analytics Report (PDF)** | [`outputs/zippto_full_report.pdf`](outputs/zippto_full_report.pdf) | Complete report covering M1–M7, Bonus analyses, charts & Q1–Q12 SQL appendix |
| **M3 Answer Table** | [`outputs/answer_table.md`](outputs/answer_table.md) | All 12 business questions with answers and exact DuckDB SQL |
| **SQL ETL Pipeline** | [`sql/01_clean_and_model.sql`](sql/01_clean_and_model.sql) | Raw load (`VARCHAR` timestamps), dedup, UTC→IST, city fix, refund linkage, store-night spine |
| **SQL Business Queries** | [`sql/02_business_questions.sql`](sql/02_business_questions.sql) | Standalone SQL queries for Q1–Q12 |
| **Interactive Dashboard (M5 + Bonus Chat)** | [`app/streamlit_app.py`](app/streamlit_app.py) | 6-tab Streamlit dashboard with filters, drill-down, restructuring simulator & live SQL chat |
| **Reproducible Notebook** | [`notebooks/zippto_analysis.ipynb`](notebooks/zippto_analysis.ipynb) | End-to-end executed Jupyter notebook |
| **Charts (300 DPI PNG)** | [`outputs/charts/`](outputs/charts/) | 8 executive charts used in reports |

---

## Answer Summary (Q1–Q12)

| # | Question | Answer |
|---|---|---|
| **Q1** | Delivered orders after cleaning (16 weeks) | **316,981** |
| **Q2** | Net GMV by city since launch (ranked) | 1. Bengaluru (**₹32.12M**), 2. Mumbai (**₹29.16M**), 3. Gurugram (**₹17.02M**), 4. Hyderabad (**₹16.82M**) |
| **Q3** | Night share of orders since launch | **16.89%** (29,343 / 173,726) |
| **Q4** | AOV (GMV) night vs. day since launch | Night **₹475.08** · Day **₹575.30** |
| **Q5** | On-time % night vs. day since launch | Night **80.31%** · Day **66.58%** |
| **Q6** | Contribution margin / order (incl. store-nights) | Night **−₹21.52** · Day **+₹97.17** |
| **Q7** | City with most negative night CM / order | **Hyderabad** (−₹52.14/ord; Gurugram −₹50.65, Mumbai −₹9.41, Bengaluru −₹1.77) |
| **Q8** | Night repeat rate (≥2 orders since launch) | **85.72%** (7,687 / 8,968 night buyers) |
| **Q9** | Refund rate (refunded GMV % of GMV) | Night **2.72%** · Day **1.81%** |
| **Q10** | Duplicate order rows removed | **3,702** (1,133 exact raw + 2,569 cross-system / spelling) |
| **Q11** | Raw rows stamped in UTC | **102,224** (30.04%, all `legacy_pos`) |
| **Q12** | Experiment night orders/user & % lift | Free **0.7467** · Control **0.6501** · Lift **+14.86%** (`p < 1e-9`) |

See [`outputs/answer_table.md`](outputs/answer_table.md) for the exact SQL query behind every answer.

---

## Key Data Quality Findings (M1)

1. **Hidden cross-system duplicates (`3,702` total):** Running `drop_duplicates()` on raw rows only catches **1,133**. The remaining **2,569** represent the same order arriving from both `app` (IST) and `legacy_pos` (UTC) or with different city spellings.
2. **UTC / IST timezone mix (`102,224` rows):** `legacy_pos` rows end in `Z` (UTC). Without converting to IST (+05:30), **8,769** delivered night orders disappear from the 00:00–04:00 window and **171** cross the Sept 28 launch boundary.
3. **+6-hour refund timestamp lag (`10,005` refunds):** Every refund row is stamped exactly 360 minutes after the original order, shifting **100% of night-order refunds (1,357)** into daytime timestamps and **2,946** evening refunds into nighttime timestamps. We join refunds back by stripping `-R` from `order_id`.
4. **13 city spelling variants → 4 canonical cities** (`0` FK mismatches vs. stores, customers, and riders post-cleaning).
5. **QA test rows:** `917` raw rows (`900` unique after dedup) with `is_test = TRUE`, `customer_id = 'C_TEST_QA'`, `gmv = ₹1.00`.

---

## Reproducing Locally

```bash
pip install -r requirements.txt

# 1. Build DuckDB database & Parquet exports (includes UTC->IST & store-cost assertions)
python src/build_pipeline.py

# 2. Run M1-M4, Bonus halo & 4-week forecast analytics
python src/analyze_all.py

# 3. Generate high-DPI report charts
python src/generate_charts.py

# 4. Build 1-page CFO Memo PDF & Full Report PDF
python src/build_reports.py

# 5. Launch interactive Streamlit dashboard (M5 + Bonus Ask-the-Data chat)
streamlit run app/streamlit_app.py
```

## Deploying Dashboard Publicly (Streamlit Community Cloud)

1. Push this repository to a **public** GitHub repo (ensure `data_clean/` parquet/duckdb files and `outputs/results.json` are included, or add `data_raw/` + Git LFS if needed — note `delivered_orders.parquet` is small & fast!).
2. Go to [share.streamlit.io](https://share.streamlit.io), connect the repo, and select `app/streamlit_app.py`.
3. Click **Deploy** — the dashboard loads directly from `data_clean/*.parquet`, `data_clean/zippto.duckdb`, and `outputs/results.json` with zero external API keys required.
