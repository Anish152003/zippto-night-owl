"""Zippto Night Owl — Interactive Executive Dashboard (M5 + Bonus Ask-the-Data Chat)."""
from __future__ import annotations

import json
import re
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
CLEAN_DIR = ROOT / "data_clean"
DB_PATH = CLEAN_DIR / "zippto.duckdb"
RESULTS_PATH = ROOT / "outputs" / "results.json"

st.set_page_config(
    page_title="Zippto Night Owl — Analytics Dashboard",
    page_icon="🦉",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Subtle executive styling
st.markdown("""
<style>
    .block-container { padding-top: 1.4rem; padding-bottom: 2rem; }
    [data-testid="stMetric"] {
        background: #F8FAFC !important;
        border: 1px solid #CBD5E1 !important;
        border-radius: 10px !important;
        padding: 10px 10px !important;
    }
    [data-testid="stMetricLabel"],
    [data-testid="stMetricLabel"] *,
    [data-testid="stMetric"] label,
    [data-testid="stMetric"] label *,
    [data-testid="stMetric"] p {
        font-size: 0.72rem !important;
        color: #0F172A !important;
        -webkit-text-fill-color: #0F172A !important;
        font-weight: 700 !important;
        opacity: 1 !important;
    }
    [data-testid="stMetricValue"],
    [data-testid="stMetricValue"] * {
        font-size: 1.28rem !important;
        color: #0F172A !important;
        -webkit-text-fill-color: #0F172A !important;
        font-weight: 800 !important;
    }
    [data-testid="stMetricDelta"],
    [data-testid="stMetricDelta"] * {
        font-weight: 600 !important;
    }
    .verdict-banner {
        background: linear-gradient(90deg, #0F172A 0%, #1E293B 100%);
        color: #F8FAFC;
        padding: 16px 20px;
        border-radius: 12px;
        border-left: 5px solid #0D9488;
        margin-bottom: 1rem;
    }
    .verdict-banner h3 { margin: 0 0 4px 0; color: #5EEAD4; font-size: 1.05rem; }
    .verdict-banner p { margin: 0; color: #E2E8F0; font-size: 0.90rem; }
</style>
""", unsafe_allow_html=True)

NAVY = "#0F172A"
TEAL = "#0D9488"
RED = "#DC2626"
AMBER = "#D97706"
GREEN = "#059669"
BLUE = "#2563EB"
SLATE = "#64748B"


@st.cache_data(show_spinner=False)
def load_data():
    orders = pd.read_parquet(CLEAN_DIR / "delivered_orders.parquet")
    spine = pd.read_parquet(CLEAN_DIR / "store_night_spine.parquet")
    # DuckDB exports numeric literals like 7.0 / 2300.0 as Decimal objects in Parquet
    orders["packaging_cost"] = orders["packaging_cost"].astype(float)
    spine["store_night_cost"] = spine["store_night_cost"].astype(float)
    results = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
    return orders, spine, results


@st.cache_resource
def get_duckdb_con():
    if DB_PATH.exists():
        return duckdb.connect(str(DB_PATH), read_only=True)
    # Portable fallback for cloud deployments without the 84 MB duckdb file:
    # register Parquet tables into an in-memory DuckDB connection.
    con = duckdb.connect(":memory:")
    con.execute(f"CREATE VIEW delivered_orders_enriched AS SELECT * FROM read_parquet('{(CLEAN_DIR / 'delivered_orders.parquet').as_posix()}')")
    con.execute(f"CREATE VIEW dim_experiment AS SELECT * FROM read_parquet('{(CLEAN_DIR / 'dim_experiment.parquet').as_posix()}')")
    con.execute(f"CREATE VIEW dim_stores AS SELECT * FROM read_parquet('{(CLEAN_DIR / 'dim_stores.parquet').as_posix()}')")
    con.execute(f"CREATE VIEW dim_customers AS SELECT * FROM read_parquet('{(CLEAN_DIR / 'dim_customers.parquet').as_posix()}')")
    con.execute(f"CREATE VIEW store_night_spine AS SELECT * FROM read_parquet('{(CLEAN_DIR / 'store_night_spine.parquet').as_posix()}')")
    return con


orders_all, spine_all, results = load_data()

# Sidebar filters
st.sidebar.markdown("## 🦉 Zippto Night Owl")
st.sidebar.caption("16 weeks · 316,981 cleaned delivered orders · IST normalized")

period_mode = st.sidebar.radio(
    "Time Window",
    ["Since Launch (W9–W16)", "All 16 Weeks (W1–W16)", "Pre-Launch (W1–W8)"],
    index=0,
)
cities = sorted(orders_all["city"].unique().tolist())
sel_cities = st.sidebar.multiselect("City", cities, default=cities)

hour_bands_order = [
    "Night (00-04)",
    "Early Morning (04-08)",
    "Morning (08-12)",
    "Afternoon (12-16)",
    "Evening (16-20)",
    "Late Evening (20-24)",
]
sel_bands = st.sidebar.multiselect("Hour Band (IST)", hour_bands_order, default=hour_bands_order)

exp_groups = ["free_delivery", "control"]
sel_groups = st.sidebar.multiselect("Experiment Group", exp_groups, default=exp_groups)

promos = sorted(orders_all["promo_code_clean"].unique().tolist())
sel_promos = st.sidebar.multiselect("Promo Code", promos, default=promos)

if period_mode == "Since Launch (W9–W16)":
    wk_min_default, wk_max_default = 9, 16
elif period_mode == "Pre-Launch (W1–W8)":
    wk_min_default, wk_max_default = 1, 8
else:
    wk_min_default, wk_max_default = 1, 16

wk_range = st.sidebar.slider("Week Range", 1, 16, (wk_min_default, wk_max_default))

# Apply filters
df = orders_all[
    (orders_all["city"].isin(sel_cities))
    & (orders_all["hour_band"].isin(sel_bands))
    & (orders_all["experiment_group"].isin(sel_groups))
    & (orders_all["promo_code_clean"].isin(sel_promos))
    & (orders_all["week_num"].between(wk_range[0], wk_range[1]))
].copy()

# Compute spine cost matching selected city/week when Night band is included
include_night = "Night (00-04)" in sel_bands
spine_filt = spine_all[
    (spine_all["city"].isin(sel_cities))
    & (spine_all["week_num"].between(wk_range[0], wk_range[1]))
] if include_night else spine_all.iloc[0:0]

# Header Banner
st.markdown("""
<div class="verdict-banner">
    <h3>CFO RECOMMENDATION: RESTRUCTURE &amp; KEEP NIGHTS — END FREE DELIVERY &amp; CONSOLIDATE GUR / HYD</h3>
    <p>Night orders lose <b>₹21.52/order</b> overall (<b>−₹631.5k</b> in 8 weeks), but <b>82.1% of losses</b> come from the free-delivery cohort (lift decayed from +36.6% in W9 to −0.03% in W16).
    At ₹25 fee, <b>Bengaluru (45.0 o/sn)</b> and <b>Mumbai (40.1 o/sn)</b> already beat breakeven (~37.2 o/sn). Consolidating Gurugram &amp; Hyderabad (4→2 night stores each) flips Nights profitable.</p>
</div>
""", unsafe_allow_html=True)

if df.empty:
    st.warning("No orders match the current filter selection. Please widen your filters in the sidebar.")
    st.stop()

# KPI Row (using exact filtered orders + allocated or full spine store cost)
n_orders = len(df)
gross_gmv = df["gmv"].sum()
net_gmv = df["net_gmv"].sum()
aov = df["gmv"].mean()
refund_rate = 100.0 * df["refund_gmv"].sum() / gross_gmv if gross_gmv > 0 else 0.0
on_time_pct = 100.0 * df["is_on_time"].mean()
cust_counts = df.groupby("customer_id")["order_id"].count()
repeat_rate = 100.0 * (cust_counts >= 2).mean() if len(cust_counts) > 0 else 0.0

# Exact store cost note: when viewing a single experiment group or promo subset, use allocated store cost;
# when viewing both groups & all promos, use full spine cost (which includes any zero-order store-nights).
if set(sel_groups) == set(exp_groups) and set(sel_promos) == set(promos):
    fixed_store_total = float(spine_filt["store_night_cost"].sum())
    cm_total = float(df["cm_before_store"].sum()) - fixed_store_total
else:
    cm_total = float(df["contribution_margin"].sum())
cm_per_order = cm_total / n_orders if n_orders > 0 else 0.0

k1, k2, k3, k4, k5, k6, k7, k8 = st.columns(8)
k1.metric("Delivered Orders", f"{n_orders:,}")
k2.metric("Gross GMV", f"₹{gross_gmv/1e6:.2f}M")
k3.metric("Net GMV", f"₹{net_gmv/1e6:.2f}M")
k4.metric("AOV (GMV)", f"₹{aov:,.1f}")
k5.metric("CM / Order", f"₹{cm_per_order:+,.2f}")
k6.metric("Repeat Rate", f"{repeat_rate:.1f}%")
k7.metric("On-Time %", f"{on_time_pct:.1f}%")
k8.metric("Refund Rate", f"{refund_rate:.2f}%")

# Tabs
tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "📊 Overview & Drill-Down",
    "💰 Unit Economics & Simulator",
    "🧪 Experiment Readout (M4)",
    "🧹 Data Quality (M1)",
    "🔮 Halo & 4-Wk Forecast",
    "💬 Ask the Data (Bonus)",
])

# ------------------------------------------------------------------
# TAB 1: OVERVIEW & DRILL-DOWN
# ------------------------------------------------------------------
with tab1:
    c1, c2 = st.columns(2)
    with c1:
        wk_agg = (
            df.groupby(["week_num", "day_night"], as_index=False)
            .agg(orders=("order_id", "count"), gmv=("gmv", "sum"), cm=("contribution_margin", "sum"))
        )
        fig_wk = px.bar(
            wk_agg, x="week_num", y="orders", color="day_night",
            barmode="stack",
            color_discrete_map={"Day": TEAL, "Night": RED},
            labels={"week_num": "Week Number", "orders": "Delivered Orders", "day_night": "Window"},
            title="Weekly Delivered Orders (Day vs. Night)",
        )
        fig_wk.update_layout(height=360, legend_title_text="", margin=dict(t=45, b=25))
        st.plotly_chart(fig_wk, use_container_width=True)

    with c2:
        heat_df = (
            df.groupby(["city", "hour_band"], as_index=False)
            .agg(cm_per_order=("contribution_margin", "mean"), orders=("order_id", "count"))
        )
        piv = heat_df.pivot(index="city", columns="hour_band", values="cm_per_order")
        cols_present = [h for h in hour_bands_order if h in piv.columns]
        piv = piv[cols_present]
        fig_hm = px.imshow(
            piv, text_auto=".1f", aspect="auto",
            color_continuous_scale="RdYlGn", color_continuous_midpoint=0,
            labels={"color": "CM / Order (₹)"},
            title="Contribution Margin / Order (₹) — City × Hour Band",
        )
        fig_hm.update_layout(height=360, margin=dict(t=45, b=25))
        st.plotly_chart(fig_hm, use_container_width=True)

    st.markdown("#### Interactive Drill-Down")
    drill_dim = st.selectbox("Drill down by:", ["city", "store_id", "hour_band", "hour_ist", "week_num", "experiment_group", "promo_code_clean"])
    drill = (
        df.groupby(drill_dim, as_index=False)
        .agg(
            orders=("order_id", "count"),
            gmv=("gmv", "sum"),
            net_gmv=("net_gmv", "sum"),
            aov=("gmv", "mean"),
            avg_discount=("discount", "mean"),
            avg_fee=("delivery_fee", "mean"),
            cm_before_store=("cm_before_store", "mean"),
            cm_per_order=("contribution_margin", "mean"),
            total_cm=("contribution_margin", "sum"),
            on_time_pct=("is_on_time", lambda s: 100.0 * s.mean()),
            refund_rate_pct=("refund_gmv", lambda s: 100.0 * s.sum() / df.loc[s.index, "gmv"].sum()),
            unique_customers=("customer_id", "nunique"),
        )
    )
    rep_tbl = (
        df.groupby([drill_dim, "customer_id"])["order_id"].count()
        .reset_index()
        .groupby(drill_dim)["order_id"]
        .apply(lambda s: 100.0 * (s >= 2).mean())
        .reset_index(name="repeat_rate_pct")
    )
    drill = drill.merge(rep_tbl, on=drill_dim, how="left")
    if drill_dim == "hour_band":
        drill["_ord"] = drill["hour_band"].map({h: i for i, h in enumerate(hour_bands_order)})
        drill = drill.sort_values("_ord").drop(columns=["_ord"])
    elif drill_dim in ["store_id", "city"]:
        drill = drill.sort_values("total_cm", ascending=True)
    else:
        drill = drill.sort_values(drill_dim)

    st.dataframe(
        drill.style.format({
            "orders": "{:,}",
            "gmv": "₹{:,.0f}",
            "net_gmv": "₹{:,.0f}",
            "aov": "₹{:,.1f}",
            "avg_discount": "₹{:,.1f}",
            "avg_fee": "₹{:,.1f}",
            "cm_before_store": "₹{:,.2f}",
            "cm_per_order": "₹{:,.2f}",
            "total_cm": "₹{:,.0f}",
            "on_time_pct": "{:.1f}%",
            "refund_rate_pct": "{:.2f}%",
            "repeat_rate_pct": "{:.1f}%",
            "unique_customers": "{:,}",
        }),
        use_container_width=True,
        hide_index=True,
    )

# ------------------------------------------------------------------
# TAB 2: UNIT ECONOMICS & SIMULATOR
# ------------------------------------------------------------------
with tab2:
    st.markdown("#### Hourly Unit Economics (Filtered Data)")
    hr = (
        df.groupby(["hour_ist", "day_night"], as_index=False)
        .agg(
            orders=("order_id", "count"),
            net_rev=("net_revenue", "mean"),
            rider=("rider_cost", "mean"),
            pkg=("packaging_cost", "mean"),
            store=("night_store_cost_alloc", "mean"),
            cm=("contribution_margin", "mean"),
        )
        .sort_values("hour_ist")
    )
    fig_hr = go.Figure()
    fig_hr.add_bar(
        x=hr["hour_ist"], y=hr["cm"],
        marker_color=[RED if v < 0 else TEAL for v in hr["cm"]],
        name="CM / Order (₹)",
        text=[f"₹{v:.0f}" for v in hr["cm"]], textposition="outside",
    )
    fig_hr.add_hline(y=0, line_color=NAVY, line_width=1)
    fig_hr.update_layout(
        title="Contribution Margin per Order by Hour (IST)",
        xaxis_title="Hour of Day (IST)", yaxis_title="CM / Order (₹)",
        xaxis=dict(dtick=1), height=360, margin=dict(t=45, b=25),
    )
    st.plotly_chart(fig_hr, use_container_width=True)

    st.markdown("#### What-If Night Restructuring Simulator (8-Week Horizon)")
    sc1, sc2, sc3, sc4 = st.columns(4)
    sim_fee = sc1.slider("Night Delivery Fee (₹)", 0, 50, 25, step=5)
    sim_gur_stores = sc2.selectbox("Gurugram Night Stores", [0, 1, 2, 3, 4], index=2)
    sim_hyd_stores = sc3.selectbox("Hyderabad Night Stores", [0, 1, 2, 3, 4], index=2)
    sim_sunset_promo = sc4.checkbox("Sunset NIGHT15 Promo", value=False)
    sc5, sc6 = st.columns(2)
    sim_retention_gh = sc5.slider("Demand Retained in Consolidated Cities (GUR/HYD, %)", 50, 100, 85, step=5) / 100.0
    sim_retention_all = sc6.slider("Demand Retained Overall After ₹ Fee Change (%)", 70, 110, 100, step=5) / 100.0

    # Base night orders from full since-launch dataset
    n_base = orders_all[(orders_all["since_launch"]) & (orders_all["is_night"])].copy()
    city_stores_map = {"Bengaluru": 4, "Mumbai": 4, "Gurugram": sim_gur_stores, "Hyderabad": sim_hyd_stores}
    sim_rows = []
    for city in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]:
        sub = n_base[n_base["city"] == city]
        n_stores = city_stores_map[city]
        if n_stores == 0:
            sim_rows.append({"City": city, "Stores": 0, "Orders (8wk)": 0, "Orders/Store-Night": 0.0,
                             "CM Before Store/Ord": 0.0, "Fixed Store Cost": 0.0, "Projected 8-Wk CM": 0.0})
            continue
        base_orders = len(sub)
        ret = sim_retention_all * (sim_retention_gh if (city in ["Gurugram", "Hyderabad"] and n_stores < 4) else 1.0)
        proj_orders = base_orders * ret
        avg_gmv = sub["gmv"].mean()
        avg_disc = 0.0 if sim_sunset_promo else sub["discount"].mean()
        cm_bs = 0.22 * (avg_gmv - avg_disc) + sim_fee - 58.0 - 7.0
        fixed = n_stores * 56 * 2300.0
        proj_cm = proj_orders * cm_bs - fixed
        sim_rows.append({
            "City": city, "Stores": n_stores, "Orders (8wk)": int(round(proj_orders)),
            "Orders/Store-Night": proj_orders / (n_stores * 56.0),
            "CM Before Store/Ord": cm_bs, "Fixed Store Cost": fixed, "Projected 8-Wk CM": proj_cm,
        })
    sim_df = pd.DataFrame(sim_rows)
    tot_proj = sim_df["Projected 8-Wk CM"].sum()
    base_cm = results["unit_economics"]["day_vs_night"][0]["contribution_margin"]
    m1, m2, m3 = st.columns(3)
    m1.metric("Current 8-Wk Night CM", f"₹{base_cm:,.0f}")
    m2.metric("Projected 8-Wk Night CM", f"₹{tot_proj:,.0f}", delta=f"₹{tot_proj - base_cm:+,.0f} swing")
    m3.metric("Annualized Projected Run-Rate", f"₹{tot_proj * (52/8):,.0f}")
    st.dataframe(
        sim_df.style.format({
            "Orders (8wk)": "{:,}",
            "Orders/Store-Night": "{:.1f}",
            "CM Before Store/Ord": "₹{:,.2f}",
            "Fixed Store Cost": "₹{:,.0f}",
            "Projected 8-Wk CM": "₹{:+,.0f}",
        }),
        use_container_width=True, hide_index=True,
    )

# ------------------------------------------------------------------
# TAB 3: EXPERIMENT READOUT (M4)
# ------------------------------------------------------------------
with tab3:
    exp = results["experiment"]
    b1, b2, b3, b4 = st.columns(4)
    b1.metric("Free Delivery Users", f"{exp['assignment_counts']['free_delivery']:,}")
    b2.metric("Control Users", f"{exp['assignment_counts']['control']:,}")
    b3.metric("SRM Check (50/50)", "PASS", delta=f"p = {exp['srm_check']['p_value']:.3f}")
    b4.metric("City Balance", "PASS", delta=f"p = {exp['city_balance_chi2']['p_value']:.3f}")

    nov_df = pd.DataFrame(exp["novelty_effect"]["weekly"])
    c_l, c_r = st.columns(2)
    with c_l:
        fig_ov = go.Figure()
        fig_ov.add_scatter(x=nov_df["week_num"], y=nov_df["free_orders"], mode="lines+markers", name="Free Delivery (₹0)", line=dict(color=RED, width=2.5))
        fig_ov.add_scatter(x=nov_df["week_num"], y=nov_df["ctrl_orders"], mode="lines+markers", name="Control (₹25)", line=dict(color=TEAL, width=2.5))
        fig_ov.update_layout(title="Weekly Night Orders: Free Delivery vs. Control", xaxis_title="Week", yaxis_title="Orders", height=350)
        st.plotly_chart(fig_ov, use_container_width=True)
    with c_r:
        fig_lt = go.Figure()
        fig_lt.add_bar(
            x=[f"W{w}" for w in nov_df["week_num"]], y=nov_df["lift_pct"],
            marker_color=[TEAL if p < 0.05 else "#94A3B8" for p in nov_df["p_value"]],
            text=[f"{v:+.1f}%" for v in nov_df["lift_pct"]], textposition="outside",
        )
        fig_lt.add_hline(y=0, line_color=NAVY)
        fig_lt.update_layout(
            title=f"Novelty Decay (Slope: {exp['novelty_effect']['trend_slope_pp_per_week']:.2f} pp/wk, p={exp['novelty_effect']['trend_p_value']:.4f})",
            yaxis_title="Orders / User Lift (%)", height=350,
        )
        st.plotly_chart(fig_lt, use_container_width=True)

    st.markdown("#### ITT & Conditional Metrics (with 95% CIs & p-values)")
    rows_exp = []
    for m in exp["itt_metrics"][:9]:
        tval = m.get("treatment_mean", m.get("treatment_rate", 0) * 100)
        cval = m.get("control_mean", m.get("control_rate", 0) * 100)
        is_rate = "treatment_rate" in m
        rows_exp.append({
            "Metric": m["metric"],
            "Free Delivery": f"{tval:.2f}%" if is_rate else f"{tval:.4f}",
            "Control": f"{cval:.2f}%" if is_rate else f"{cval:.4f}",
            "Lift %": f"{m['lift_pct']:+.2f}%",
            "p-value": "< 0.001" if m["p_value"] < 0.001 else f"{m['p_value']:.4f}",
            "Sig (α=0.05)": "Yes" if m["significant_005"] else "No",
        })
    st.dataframe(pd.DataFrame(rows_exp), use_container_width=True, hide_index=True)
    st.caption("Note: 'Night CM (incl. allocated store cost)' shows a sign-flip % lift because Control is slightly negative (−₹5.41/user vs −₹24.58/user, a −₹19.17/user worsening).")

    st.markdown("#### Experiment Results by City")
    st.dataframe(
        pd.DataFrame(exp["by_city"]).style.format({
            "free_orders_per_user": "{:.4f}", "ctrl_orders_per_user": "{:.4f}",
            "orders_lift_pct": "{:+.2f}%", "orders_p_value": "{:.4f}",
            "free_conv_pct": "{:.2f}%", "ctrl_conv_pct": "{:.2f}%",
            "cm_bs_diff_per_user": "₹{:+.2f}", "cm_bs_p_value": "{:.2e}",
        }),
        use_container_width=True, hide_index=True,
    )

# ------------------------------------------------------------------
# TAB 4: DATA QUALITY (M1)
# ------------------------------------------------------------------
with tab4:
    m1a = results["m1_audit"]
    funnel = pd.DataFrame([
        {"Stage": "1. Raw orders.csv", "Rows": m1a["raw_rows"], "Removed": 0, "Note": "Includes duplicates, test orders, UTC timestamps, refunds, cancelled"},
        {"Stage": "2. After deduplication (order_id, status)", "Rows": m1a["after_dedup_rows"], "Removed": -m1a["total_duplicates_removed"], "Note": f"{m1a['exact_raw_duplicates']:,} exact raw + {m1a['cross_system_or_spelling_duplicates']:,} cross-system/spelling"},
        {"Stage": "3. After removing QA test orders", "Rows": m1a["after_test_removal_rows"], "Removed": -m1a["test_rows_unique_removed"], "Note": f"{m1a['test_rows_raw']:,} raw test rows (C_TEST_QA, gmv=₹1.00)"},
        {"Stage": "4. Delivered orders (primary table)", "Rows": 316981, "Removed": -(m1a["after_test_removal_rows"] - 316981), "Note": "10,005 REFUNDED linked back by order_id; 8,661 CANCELLED excluded from GMV"},
    ])
    st.dataframe(funnel, use_container_width=True, hide_index=True)

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("#### City Spelling Standardization (13 → 4)")
        st.dataframe(pd.DataFrame(m1a["city_mapping"]), use_container_width=True, hide_index=True)
    with c2:
        st.markdown("#### Timestamp & Refund Trap Summary")
        rt = m1a["refund_trap"]
        st.info(f"**UTC → IST Fix**: **{m1a['utc_rows_raw']:,}** raw rows (`legacy_pos`) stamped in UTC. Without conversion, night orders drop from **29,343 → {m1a['naive_night_orders_without_tz_fix']:,}** ({m1a['utc_shifted_into_night_delivered']:,} delivered night orders misclassified!).")
        st.warning(f"**+6-Hour Refund Lag**: ALL **{int(rt['night_order_refunds']):,}** night-order refunds are timestamped in the **daytime** (06:00–09:59 IST), while **{int(rt['day_refunds_stamped_night']):,}** evening-order refunds carry **nighttime** timestamps (00:00–03:59 IST). Joining refunds by `base_order_id` fixes this completely.")

# ------------------------------------------------------------------
# TAB 5: BONUS HALO & 4-WEEK FORECAST
# ------------------------------------------------------------------
with tab5:
    col_h, col_f = st.columns(2)
    with col_h:
        st.markdown("#### Daytime Halo Check (Bonus 1)")
        halo = results["bonus_daytime_halo"]
        tdf = pd.DataFrame(halo["by_night_tier"])
        fig_halo = px.bar(
            tdf.melt(id_vars="segment", value_vars=["pre_day_orders", "post_day_orders"], var_name="Period", value_name="Avg Day Orders/User"),
            x="segment", y="Avg Day Orders/User", color="Period", barmode="group",
            color_discrete_map={"pre_day_orders": "#94A3B8", "post_day_orders": TEAL},
            title="Day Orders per User: Pre vs. Post Launch",
        )
        fig_halo.update_layout(height=340, legend_title_text="")
        st.plotly_chart(fig_halo, use_container_width=True)
        st.caption(
            f"**DiD (Night vs. Non-Night)**: {halo['did_day_orders']['diff']:+.3f} orders/user (p={halo['did_day_orders']['p_value']:.3f}) · "
            f"**Causal ITT (Free vs. Control)**: {halo['causal_itt_day_orders']['diff']:+.3f} orders/user (p={halo['causal_itt_day_orders']['p_value']:.3f}). **No daytime halo detected.**"
        )

    with col_f:
        st.markdown("#### 4-Week Night Demand Forecast (Bonus 2)")
        fc = results["bonus_forecast"]
        hist_d = pd.DataFrame(fc["history_daily"])
        pred_d = pd.DataFrame(fc["forecast_daily"])
        fig_fc = go.Figure()
        fig_fc.add_scatter(x=hist_d["date"], y=hist_d["night_orders"], mode="lines+markers", name="Actual", line=dict(color=NAVY, width=1.8))
        fig_fc.add_scatter(x=pred_d["date"], y=pred_d["forecast_orders"], mode="lines+markers", name="Forecast", line=dict(color=TEAL, dash="dash", width=2.2))
        fig_fc.add_scatter(x=pred_d["date"], y=pred_d["high_95"], mode="lines", line=dict(width=0), showlegend=False)
        fig_fc.add_scatter(x=pred_d["date"], y=pred_d["low_95"], mode="lines", line=dict(width=0), fill="tonexty", fillcolor="rgba(13,148,136,0.16)", name="95% PI")
        fig_fc.update_layout(title=f"Holt-Winters Forecast (14d Backtest MAPE = {fc['backtest_14d']['hw_mape_pct']:.2f}%)", yaxis_title="Daily Night Orders", height=340)
        st.plotly_chart(fig_fc, use_container_width=True)
        st.caption(f"Projected W17–W20 total: **{fc['total_forecast_4wk_orders']:,.0f} orders** vs. **{fc['avg_recent_4wk_orders']:,.0f}** in W13–W16 (linear trend: {fc['linear_trend']['daily_slope_orders']:+.2f} orders/day).")

# ------------------------------------------------------------------
# TAB 6: BONUS ASK THE DATA CHAT (NO API KEY NEEDED — LIVE DUCKDB!)
# ------------------------------------------------------------------
with tab6:
    st.markdown("#### Ask the Data — Live DuckDB Natural-Language Assistant")
    st.caption("Ask any question about Zippto Night Owl in plain English (deterministic intent-to-SQL engine — no external API key required), or run your own read-only SQL directly against `zippto.duckdb`.")

    sample_qs = [
        "Which city has the worst night margin?",
        "Compare free delivery vs control",
        "What is the night repeat rate by city?",
        "Show top 5 stores by night orders",
        "What is the refund rate for night vs day?",
        "Show promo code performance at night",
        "Show weekly night orders and margin",
        "What is on-time % by hour band?",
    ]
    cols_s = st.columns(4)
    clicked_q = None
    for i, sq in enumerate(sample_qs):
        if cols_s[i % 4].button(sq, key=f"sq_{i}", use_container_width=True):
            clicked_q = sq

    user_q = st.text_input("Ask a question:", value=clicked_q or "", placeholder="e.g., Show night margin by city or compare free delivery vs control")

    def nl_to_sql(q: str) -> tuple[str, str]:
        ql = q.lower().strip()
        if any(k in ql for k in ["worst", "most negative", "city margin", "night margin by city", "by city"]):
            return (
                "Here is night unit economics ranked by contribution margin per order across all 4 cities (since launch):",
                """SELECT city, COUNT(*) AS night_orders,
       ROUND(AVG(gmv), 2) AS aov,
       ROUND(AVG(cm_before_store), 2) AS cm_before_store,
       ROUND(AVG(night_store_cost_alloc), 2) AS store_cost_per_ord,
       ROUND(AVG(contribution_margin), 2) AS cm_per_order,
       ROUND(SUM(contribution_margin), 0) AS total_cm
FROM delivered_orders_enriched
WHERE since_launch AND is_night
GROUP BY city ORDER BY cm_per_order ASC"""
            )
        if any(k in ql for k in ["experiment", "free", "control", "lift", "a/b"]):
            return (
                "Comparison of Free Delivery vs. Control across assigned users (night orders since launch):",
                """WITH u AS (
  SELECT e.experiment_group, e.customer_id,
         COUNT(o.order_id) AS night_orders,
         COALESCE(SUM(o.gmv), 0) AS night_gmv,
         COALESCE(SUM(o.cm_before_store), 0) AS night_cm_bs
  FROM dim_experiment e
  LEFT JOIN delivered_orders_enriched o
    ON e.customer_id = o.customer_id AND o.since_launch AND o.is_night
  GROUP BY 1, 2
)
SELECT experiment_group, COUNT(*) AS users,
       SUM(night_orders) AS total_night_orders,
       ROUND(AVG(night_orders), 4) AS orders_per_user,
       ROUND(100.0 * AVG(CASE WHEN night_orders > 0 THEN 1.0 ELSE 0.0 END), 2) AS conversion_pct,
       ROUND(AVG(night_gmv), 2) AS gmv_per_user,
       ROUND(AVG(night_cm_bs), 2) AS var_cm_per_user
FROM u GROUP BY 1 ORDER BY 1 DESC"""
            )
        if "repeat" in ql:
            return (
                "Night repeat rate (% of night buyers with 2+ orders since launch) by city:",
                """WITH cn AS (
  SELECT city, customer_id, COUNT(*) AS n
  FROM delivered_orders_enriched
  WHERE since_launch AND is_night
  GROUP BY 1, 2
)
SELECT city, COUNT(*) AS night_customers,
       SUM(CASE WHEN n >= 2 THEN 1 ELSE 0 END) AS repeat_customers,
       ROUND(100.0 * AVG(CASE WHEN n >= 2 THEN 1.0 ELSE 0.0 END), 2) AS repeat_rate_pct,
       ROUND(AVG(n), 2) AS avg_night_orders_per_buyer
FROM cn GROUP BY 1 ORDER BY repeat_rate_pct DESC"""
            )
        if "store" in ql:
            return (
                "Store-level night performance since launch (orders/store-night vs. ~37.2 breakeven at ₹25 fee):",
                """SELECT store_id, city, COUNT(*) AS night_orders,
       ROUND(COUNT(*) / 56.0, 2) AS orders_per_store_night,
       ROUND(AVG(cm_before_store), 2) AS cm_before_store,
       ROUND(AVG(contribution_margin), 2) AS cm_per_order,
       ROUND(SUM(contribution_margin), 0) AS total_cm
FROM delivered_orders_enriched
WHERE since_launch AND is_night
GROUP BY 1, 2 ORDER BY night_orders DESC"""
            )
        if "refund" in ql:
            return (
                "Refund rate (attributed to original order time window, fixing the +6h refund lag):",
                """SELECT day_night, COUNT(*) AS orders,
       SUM(CASE WHEN is_refunded THEN 1 ELSE 0 END) AS refunded_orders,
       ROUND(100.0 * SUM(refund_gmv) / SUM(gmv), 2) AS refund_gmv_pct,
       ROUND(SUM(refund_gmv), 0) AS refunded_gmv_inr
FROM delivered_orders_enriched
WHERE since_launch
GROUP BY 1 ORDER BY 1 DESC"""
            )
        if "promo" in ql or "discount" in ql or "night15" in ql:
            return (
                "Night promo code economics (since launch):",
                """SELECT promo_code_clean, COUNT(*) AS orders,
       ROUND(AVG(gmv), 2) AS aov,
       ROUND(AVG(discount), 2) AS avg_discount,
       ROUND(AVG(delivery_fee), 2) AS avg_fee,
       ROUND(AVG(cm_before_store), 2) AS cm_before_store,
       ROUND(AVG(contribution_margin), 2) AS cm_per_order
FROM delivered_orders_enriched
WHERE since_launch AND is_night
GROUP BY 1 ORDER BY orders DESC"""
            )
        if "week" in ql:
            return (
                "Weekly night orders, AOV, and contribution margin (W9–W16):",
                """SELECT week_num, CAST(MIN(week_start) AS VARCHAR) AS week_start,
       COUNT(*) AS night_orders,
       ROUND(AVG(gmv), 2) AS aov,
       ROUND(AVG(contribution_margin), 2) AS cm_per_order,
       ROUND(SUM(contribution_margin), 0) AS total_cm
FROM delivered_orders_enriched
WHERE since_launch AND is_night
GROUP BY week_num ORDER BY week_num"""
            )
        if "on-time" in ql or "ontime" in ql or "hour" in ql or "sla" in ql:
            return (
                "On-time delivery % and margin by hour band (IST, since launch):",
                """SELECT hour_band, MIN(hour_ist) AS min_hr, COUNT(*) AS orders,
       ROUND(100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct,
       ROUND(AVG(delivered_minutes), 2) AS avg_delivered_min,
       ROUND(AVG(contribution_margin), 2) AS cm_per_order
FROM delivered_orders_enriched
WHERE since_launch
GROUP BY 1 ORDER BY min_hr"""
            )
        return (
            "Default summary — Night vs. Day since launch (try asking about city margin, experiment, repeat rate, stores, refunds, promo, weekly trend, or on-time %):",
            """SELECT day_night, COUNT(*) AS orders,
       ROUND(AVG(gmv), 2) AS aov,
       ROUND(100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct,
       ROUND(100.0 * SUM(refund_gmv) / SUM(gmv), 2) AS refund_pct,
       ROUND(AVG(contribution_margin), 2) AS cm_per_order,
       ROUND(SUM(contribution_margin), 0) AS total_cm
FROM delivered_orders_enriched
WHERE since_launch
GROUP BY 1 ORDER BY 1 DESC"""
        )

    if user_q:
        desc, sql_gen = nl_to_sql(user_q)
        st.markdown(f"**Answer:** {desc}")
        with st.expander("View Generated SQL", expanded=False):
            st.code(sql_gen, language="sql")
        con = get_duckdb_con()
        res_df = con.execute(sql_gen).df()
        st.dataframe(res_df, use_container_width=True, hide_index=True)

    st.divider()
    with st.expander("Run Custom Read-Only SQL Query against zippto.duckdb"):
        default_sql = "SELECT city, day_night, COUNT(*) AS orders, ROUND(AVG(contribution_margin), 2) AS cm_per_order\nFROM delivered_orders_enriched\nWHERE since_launch\nGROUP BY 1, 2 ORDER BY 1, 2 DESC"
        custom_sql = st.text_area("SQL Query (SELECT / WITH only):", value=default_sql, height=110)
        if st.button("Execute SQL"):
            s_clean = custom_sql.strip().upper()
            if not (s_clean.startswith("SELECT") or s_clean.startswith("WITH")):
                st.error("Only read-only SELECT / WITH queries are allowed.")
            else:
                try:
                    con = get_duckdb_con()
                    st.dataframe(con.execute(custom_sql).df(), use_container_width=True, hide_index=True)
                except Exception as exc:
                    st.error(f"SQL Error: {exc}")
