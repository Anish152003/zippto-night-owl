"""Generate high-DPI publication-grade charts for the Zippto Night Owl report and CFO memo."""
from __future__ import annotations

import json
from pathlib import Path

import duckdb
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "outputs" / "charts"
RES_PATH = ROOT / "outputs" / "results.json"
DB_PATH = ROOT / "data_clean" / "zippto.duckdb"

# Executive palette
NAVY = "#0F172A"
SLATE = "#475569"
LIGHT_SLATE = "#94A3B8"
GRID = "#E2E8F0"
TEAL = "#0D9488"
TEAL_DARK = "#0F766E"
BLUE = "#2563EB"
RED = "#DC2626"
RED_LIGHT = "#FCA5A5"
AMBER = "#D97706"
GREEN = "#059669"
PURPLE = "#7C3AED"
BG = "#FFFFFF"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 9.5,
    "axes.titlesize": 11.5,
    "axes.titleweight": "bold",
    "axes.titlecolor": NAVY,
    "axes.labelsize": 9.5,
    "axes.labelcolor": SLATE,
    "axes.edgecolor": GRID,
    "axes.linewidth": 0.9,
    "xtick.color": SLATE,
    "ytick.color": SLATE,
    "figure.facecolor": BG,
    "axes.facecolor": BG,
    "savefig.dpi": 240,
    "savefig.bbox": "tight",
    "savefig.facecolor": BG,
})


def style_ax(ax, grid_axis="y"):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(GRID)
    ax.spines["bottom"].set_color(GRID)
    ax.grid(axis=grid_axis, color=GRID, linewidth=0.7, linestyle="-", alpha=0.8)
    ax.set_axisbelow(True)


def make_unit_econ_waterfall(r: dict):
    dn = {x["day_night"]: x for x in r["unit_economics"]["day_vs_night"]}
    grp = {x["experiment_group"]: x for x in r["unit_economics"]["night_by_experiment_group"]}

    day = dn["Day"]
    night_c = grp["control"]
    night_f = grp["free_delivery"]

    fig, axes = plt.subplots(1, 3, figsize=(13.2, 4.6), sharey=True)
    panels = [
        ("Day Orders (06–24 IST)\nFee: ₹15 | n = 144,383", [
            ("Goods\nMargin", day["goods_margin_per_order"], GREEN),
            ("Delivery\nFee", day["delivery_fee_per_order"], TEAL),
            ("Rider\nCost", -day["rider_cost_per_order"], RED),
            ("Pack.\nCost", -day["packaging_cost_per_order"], AMBER),
            ("Store\nCost", 0.0, LIGHT_SLATE),
            ("Net CM", day["cm_per_order"], GREEN),
        ]),
        ("Night Control (00–04 IST)\nFee: ₹25 | n = 13,589", [
            ("Goods\nMargin", night_c["net_rev_per_order"] - night_c["avg_delivery_fee"], GREEN),
            ("Delivery\nFee", night_c["avg_delivery_fee"], TEAL),
            ("Rider\nCost", -night_c["rider_cost_per_order"], RED),
            ("Pack.\nCost", -night_c["packaging_cost_per_order"], AMBER),
            ("Store\nCost", -night_c["store_cost_per_order"], PURPLE),
            ("Net CM", night_c["cm_per_order"], RED),
        ]),
        ("Night Free Delivery (00–04 IST)\nFee: ₹0 | n = 15,754", [
            ("Goods\nMargin", night_f["net_rev_per_order"] - night_f["avg_delivery_fee"], GREEN),
            ("Delivery\nFee", 0.0, LIGHT_SLATE),
            ("Rider\nCost", -night_f["rider_cost_per_order"], RED),
            ("Pack.\nCost", -night_f["packaging_cost_per_order"], AMBER),
            ("Store\nCost", -night_f["store_cost_per_order"], PURPLE),
            ("Net CM", night_f["cm_per_order"], RED),
        ]),
    ]

    for ax, (title, items) in zip(axes, panels):
        style_ax(ax, "y")
        running = 0.0
        for i, (lbl, val, col) in enumerate(items):
            if i == len(items) - 1:
                bottom = 0.0 if val >= 0 else val
                height = abs(val)
                ax.bar(i, height, bottom=bottom, color=col, width=0.62, edgecolor="none", zorder=3)
                txt_y = val + (5 if val >= 0 else -11)
                ax.text(i, txt_y, f"₹{val:+.1f}", ha="center", va="bottom" if val >= 0 else "top",
                        fontsize=8.8, fontweight="bold", color=col)
            else:
                bottom = running if val >= 0 else running + val
                height = abs(val)
                ax.bar(i, max(height, 0.6), bottom=bottom, color=col, width=0.62, edgecolor="none", zorder=3)
                running += val
                if abs(val) >= 0.5:
                    y_pos = bottom + height + 3.5 if val >= 0 else bottom - 4.5
                    ax.text(i, y_pos, f"{val:+.0f}", ha="center", va="bottom" if val >= 0 else "top",
                            fontsize=7.8, color=NAVY, fontweight="bold")
                else:
                    ax.text(i, running + 3.5, "0", ha="center", va="bottom", fontsize=7.5, color=LIGHT_SLATE)
        ax.axhline(0, color=NAVY, linewidth=0.9, zorder=2)
        ax.set_xticks(range(len(items)))
        ax.set_xticklabels([x[0] for x in items], fontsize=7.8)
        ax.set_title(title, fontsize=10, pad=10)

    axes[0].set_ylabel("INR per Delivered Order (₹)")
    axes[0].set_ylim(-60, 165)
    fig.suptitle("Unit Economics Waterfall: Per-Order Contribution Margin (Since Launch, W9–W16)",
                 fontsize=13, fontweight="bold", color=NAVY, y=1.03)
    fig.text(0.5, -0.03,
             "Source: Zippto cleaned delivered orders (W9–W16, 2026-09-28 to 2026-11-22). Night store cost = ₹2,300/store-night allocated across 16 night-enabled stores × 56 nights.",
             ha="center", fontsize=8, color=SLATE)
    fig.savefig(OUT_DIR / "01_unit_econ_waterfall.png")
    plt.close(fig)


def make_cm_by_hour(r: dict):
    df = pd.DataFrame(r["unit_economics"]["by_hour"])
    fig, ax1 = plt.subplots(figsize=(11.2, 4.4))
    style_ax(ax1, "y")

    # Shade night zone
    ax1.axvspan(-0.5, 3.5, color="#FEE2E2", alpha=0.5, label="Night Window (00–04 IST)", zorder=0)
    # Show empty 04-05 slot clearly
    hours = list(range(24))
    df_full = pd.DataFrame({"hour_ist": hours}).merge(df, on="hour_ist", how="left")

    bar_colors = [RED if (pd.notna(v) and v < 0) else (TEAL if pd.notna(v) else GRID) for v in df_full["cm_per_order"]]
    ax1.bar(df_full["hour_ist"], df_full["cm_per_order"].fillna(0), color=bar_colors, width=0.68, zorder=3, label="CM / Order (₹)")
    ax1.axhline(0, color=NAVY, linewidth=0.9, zorder=2)

    for _, row in df_full.dropna(subset=["cm_per_order"]).iterrows():
        v = row["cm_per_order"]
        if row["hour_ist"] in [0, 1, 2, 3]:
            ax1.text(row["hour_ist"], v - 3.5, f"₹{v:.0f}", ha="center", va="top", fontsize=7.6, color=RED, fontweight="bold")
        elif row["hour_ist"] in [6, 12, 19, 22, 23]:
            ax1.text(row["hour_ist"], v + 2.5, f"₹{v:.0f}", ha="center", va="bottom", fontsize=7.4, color=TEAL_DARK, fontweight="bold")

    ax2 = ax1.twinx()
    ax2.spines["top"].set_visible(False)
    ax2.spines["left"].set_visible(False)
    ax2.spines["right"].set_color(GRID)
    ax2.plot(df_full["hour_ist"], df_full["orders"].fillna(0), color=NAVY, marker="o", markersize=4, linewidth=1.6, label="Delivered Orders", zorder=4)
    ax2.set_ylabel("Delivered Orders (8 Weeks)", color=NAVY)
    ax2.yaxis.set_major_formatter(mtick.StrMethodFormatter("{x:,.0f}"))

    ax1.set_xticks(hours)
    ax1.set_xticklabels([f"{h:02d}" for h in hours], fontsize=8)
    ax1.set_xlabel("Order Hour (IST)")
    ax1.set_ylabel("Contribution Margin / Order (₹)")
    ax1.set_ylim(-55, 122)
    ax1.text(1.5, 114, "NIGHT\n00:00–04:00", ha="center", va="top", fontsize=8, fontweight="bold", color=RED)
    ax1.text(4.5, 6, "Closed\n04–06", ha="center", va="bottom", fontsize=6.8, color=LIGHT_SLATE)

    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper center", bbox_to_anchor=(0.5, -0.14),
               ncol=3, frameon=True, facecolor="white", edgecolor=GRID, fontsize=8.2)
    ax1.set_title("Contribution Margin & Order Volume by Hour of Day (IST, Since Launch)", pad=12)
    fig.savefig(OUT_DIR / "02_cm_by_hour_band.png")
    plt.close(fig)


def make_city_breakeven(r: dict):
    city_dn = pd.DataFrame(r["unit_economics"]["by_city_day_night"])
    night_c = city_dn[city_dn["day_night"] == "Night"].copy()
    be = pd.DataFrame(r["unit_economics"]["breakeven_by_city"])
    m = night_c.merge(be[["city", "orders_per_store_night", "breakeven_orders_per_sn", "breakeven_orders_per_sn_ctrl"]], on="city")
    m = m.sort_values("cm_per_order", ascending=True)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 4.4))

    # Left: CM per Night Order by City
    style_ax(ax1, "x")
    y_pos = np.arange(len(m))
    ax1.barh(y_pos, m["cm_per_order"], color=RED, height=0.55, zorder=3, label="Blended CM / Night Order (₹)")
    ax1.axvline(0, color=NAVY, linewidth=0.9)
    for i, row in enumerate(m.itertuples()):
        lbl = f"₹{row.cm_per_order:.2f}\n(Loss: ₹{row.total_cm/1e3:.0f}k)"
        if row.cm_per_order < -22:
            ax1.text(row.cm_per_order + 1.8, i, lbl, va="center", ha="left", fontsize=8, fontweight="bold", color="white", zorder=5)
        else:
            ax1.text(row.cm_per_order - 1.5, i, lbl, va="center", ha="right", fontsize=8, fontweight="bold", color=RED, zorder=5)
    ax1.set_yticks(y_pos)
    ax1.set_yticklabels(m["city"], fontsize=9.5, fontweight="bold")
    ax1.set_xlim(-62, 4)
    ax1.set_xlabel("Contribution Margin per Night Order (₹)")
    ax1.set_title("Night Contribution Margin per Order by City", pad=10)

    # Right: Orders per Store-Night vs Breakeven
    style_ax(ax2, "x")
    ax2.barh(y_pos, m["orders_per_store_night"], color=[TEAL if v >= b else AMBER for v, b in zip(m["orders_per_store_night"], m["breakeven_orders_per_sn_ctrl"])],
             height=0.52, zorder=3, label="Actual Orders / Store-Night")
    ax2.axvline(m["breakeven_orders_per_sn_ctrl"].mean(), color=GREEN, linestyle="--", linewidth=1.8, zorder=4,
                label=f"Breakeven @ ₹25 Fee ({m['breakeven_orders_per_sn_ctrl'].mean():.1f}/sn)")
    ax2.axvline(m["breakeven_orders_per_sn"].mean(), color=RED, linestyle=":", linewidth=1.8, zorder=4,
                label=f"Breakeven Blended ({m['breakeven_orders_per_sn'].mean():.1f}/sn)")
    for i, row in enumerate(m.itertuples()):
        ax2.text(row.orders_per_store_night + 0.8, i, f"{row.orders_per_store_night:.1f}", va="center", ha="left",
                 fontsize=8.5, fontweight="bold", color=NAVY)
    ax2.set_yticks(y_pos)
    ax2.set_yticklabels(m["city"], fontsize=9.5, fontweight="bold")
    ax2.set_xlim(0, 56)
    ax2.set_xlabel("Orders per Store-Night (4 stores × 56 nights/city)")
    ax2.set_title("Store Utilization vs. Breakeven Threshold", pad=10)
    ax2.legend(loc="lower right", fontsize=7.6, frameon=True, facecolor="white", edgecolor=GRID)

    fig.suptitle("City Night Economics: BLR & MUM Clear ₹25-Fee Breakeven; GUR & HYD Are 38% Below",
                 fontsize=12.5, fontweight="bold", color=NAVY, y=1.02)
    fig.savefig(OUT_DIR / "03_city_economics_breakeven.png")
    plt.close(fig)


def make_experiment_novelty(r: dict):
    nov = pd.DataFrame(r["experiment"]["novelty_effect"]["weekly"])
    slope = r["experiment"]["novelty_effect"]["trend_slope_pp_per_week"]
    pval = r["experiment"]["novelty_effect"]["trend_p_value"]
    r2 = r["experiment"]["novelty_effect"]["trend_r_squared"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.4, 4.4))
    wlabels = [f"W{w}\n({d[5:]})" for w, d in zip(nov["week_num"], nov["week_start"])]
    x = np.arange(len(nov))

    # Left: Weekly orders Free vs Control
    style_ax(ax1, "y")
    ax1.plot(x, nov["free_orders"], color=RED, marker="o", linewidth=2.2, markersize=6, label="Free Delivery (₹0 fee)")
    ax1.plot(x, nov["ctrl_orders"], color=TEAL, marker="s", linewidth=2.2, markersize=6, label="Control (₹25 fee)")
    ax1.fill_between(x, nov["ctrl_orders"], nov["free_orders"], where=nov["free_orders"] >= nov["ctrl_orders"],
                     color=RED, alpha=0.10, interpolate=True)
    ax1.set_xticks(x)
    ax1.set_xticklabels(wlabels, fontsize=8)
    ax1.set_ylabel("Weekly Delivered Night Orders")
    ax1.set_ylim(1450, 2450)
    ax1.yaxis.set_major_formatter(mtick.StrMethodFormatter("{x:,.0f}"))
    ax1.set_title("Weekly Night Order Volume by Group", pad=10)
    ax1.legend(loc="upper right", fontsize=8.3, frameon=True, facecolor="white", edgecolor=GRID)
    ax1.annotate(f"W16 gap:\n+16 orders\n(-0.03% / user)", xy=(7, 1777), xytext=(5.5, 2130),
                 arrowprops=dict(arrowstyle="->", color=SLATE), fontsize=8, fontweight="bold", color=NAVY)

    # Right: Lift % decay + trendline
    style_ax(ax2, "y")
    bar_cols = [TEAL if p < 0.05 else LIGHT_SLATE for p in nov["p_value"]]
    ax2.bar(x, nov["lift_pct"], color=bar_cols, width=0.58, zorder=3, label="Weekly Lift % (shaded = p<0.05)")
    # Trendline
    z = np.polyfit(x, nov["lift_pct"], 1)
    ax2.plot(x, np.polyval(z, x), color=RED, linestyle="--", linewidth=2, zorder=4,
             label=f"Trend: {slope:.2f} pp/wk (R²={r2:.2f}, p={pval:.4f})")
    ax2.axhline(0, color=NAVY, linewidth=0.9)
    for i, row in nov.iterrows():
        y_t = row["lift_pct"] + (1.2 if row["lift_pct"] >= 0 else -2.5)
        ax2.text(i, y_t, f"{row['lift_pct']:+.1f}%", ha="center", va="bottom" if row["lift_pct"] >= 0 else "top",
                 fontsize=7.7, fontweight="bold", color=NAVY if row["p_value"] < 0.05 else SLATE)
    ax2.set_xticks(x)
    ax2.set_xticklabels(wlabels, fontsize=8)
    ax2.set_ylabel("Orders / Assigned User Lift (%)")
    ax2.set_ylim(-6, 44)
    ax2.set_title("Novelty Decay: Free-Delivery Lift Vanishes by Week 16", pad=10)
    ax2.legend(loc="upper right", fontsize=7.9, frameon=True, facecolor="white", edgecolor=GRID)

    fig.suptitle("Free-Delivery Experiment Novelty Check (Weeks 9–16)", fontsize=12.5, fontweight="bold", color=NAVY, y=1.02)
    fig.savefig(OUT_DIR / "04_experiment_novelty.png")
    plt.close(fig)


def make_experiment_forest(r: dict):
    itt = {m["metric"]: m for m in r["experiment"]["itt_metrics"]}
    cond = {m["metric"]: m for m in r["experiment"]["conditional_metrics"]}
    ord_m = {m["metric"]: m for m in r["experiment"]["order_level_metrics"]}

    rows = [
        ("Night Conversion\n(≥1 order)", itt["Night conversion rate (≥1 night order)"]["lift_pct"],
         itt["Night conversion rate (≥1 night order)"]["ci_95_low_pp"] / (itt["Night conversion rate (≥1 night order)"]["control_rate"] * 100) * 100,
         itt["Night conversion rate (≥1 night order)"]["ci_95_high_pp"] / (itt["Night conversion rate (≥1 night order)"]["control_rate"] * 100) * 100,
         itt["Night conversion rate (≥1 night order)"]["p_value"]),
        ("Orders / Buyer\n(Frequency)", cond["Night orders per night buyer (frequency)"]["lift_pct"],
         cond["Night orders per night buyer (frequency)"]["ci_95_low"] / cond["Night orders per night buyer (frequency)"]["control_mean"] * 100,
         cond["Night orders per night buyer (frequency)"]["ci_95_high"] / cond["Night orders per night buyer (frequency)"]["control_mean"] * 100,
         cond["Night orders per night buyer (frequency)"]["p_value"]),
        ("Night Orders /\nAssigned User", itt["Night orders per assigned user"]["lift_pct"],
         itt["Night orders per assigned user"]["ci_95_low"] / itt["Night orders per assigned user"]["control_mean"] * 100,
         itt["Night orders per assigned user"]["ci_95_high"] / itt["Night orders per assigned user"]["control_mean"] * 100,
         itt["Night orders per assigned user"]["p_value"]),
        ("Night AOV\n(per order)", ord_m["Night AOV (GMV per night order, INR)"]["lift_pct"],
         ord_m["Night AOV (GMV per night order, INR)"]["ci_95_low"] / ord_m["Night AOV (GMV per night order, INR)"]["control_mean"] * 100,
         ord_m["Night AOV (GMV per night order, INR)"]["ci_95_high"] / ord_m["Night AOV (GMV per night order, INR)"]["control_mean"] * 100,
         ord_m["Night AOV (GMV per night order, INR)"]["p_value"]),
        ("Night Net Rev /\nAssigned User", itt["Night net revenue per assigned user (INR)"]["lift_pct"],
         itt["Night net revenue per assigned user (INR)"]["ci_95_low"] / itt["Night net revenue per assigned user (INR)"]["control_mean"] * 100,
         itt["Night net revenue per assigned user (INR)"]["ci_95_high"] / itt["Night net revenue per assigned user (INR)"]["control_mean"] * 100,
         itt["Night net revenue per assigned user (INR)"]["p_value"]),
        ("Night Var. CM /\nAssigned User", itt["Night CM before store cost per assigned user (INR)"]["lift_pct"],
         itt["Night CM before store cost per assigned user (INR)"]["ci_95_low"] / itt["Night CM before store cost per assigned user (INR)"]["control_mean"] * 100,
         itt["Night CM before store cost per assigned user (INR)"]["ci_95_high"] / itt["Night CM before store cost per assigned user (INR)"]["control_mean"] * 100,
         itt["Night CM before store cost per assigned user (INR)"]["p_value"]),
        ("Day Orders /\nAssigned User", itt["Day orders per assigned user (since launch)"]["lift_pct"],
         itt["Day orders per assigned user (since launch)"]["ci_95_low"] / itt["Day orders per assigned user (since launch)"]["control_mean"] * 100,
         itt["Day orders per assigned user (since launch)"]["ci_95_high"] / itt["Day orders per assigned user (since launch)"]["control_mean"] * 100,
         itt["Day orders per assigned user (since launch)"]["p_value"]),
    ][::-1]

    fig, ax = plt.subplots(figsize=(10.2, 4.7))
    style_ax(ax, "x")
    y = np.arange(len(rows))
    ax.axvline(0, color=NAVY, linestyle="--", linewidth=1.2, zorder=2)

    for i, (lbl, est, lo, hi, p) in enumerate(rows):
        if p >= 0.05:
            col = LIGHT_SLATE
        elif ("CM" in lbl or "Net Rev" in lbl) and est < 0:
            col = RED
        elif est > 0:
            col = TEAL
        else:
            col = RED
        ax.errorbar(est, i, xerr=[[est - lo], [hi - est]], fmt="o", color=col, ecolor=col,
                    elinewidth=2.4, capsize=4.5, markersize=8, zorder=4)
        p_txt = "p < 0.001" if p < 0.001 else f"p = {p:.3f}"
        ax.text(max(hi, est) + 1.4, i, f"{est:+.2f}%  ({p_txt})", va="center", ha="left",
                fontsize=8.2, fontweight="bold", color=col if col != LIGHT_SLATE else SLATE)

    ax.set_yticks(y)
    ax.set_yticklabels([x[0] for x in rows], fontsize=9)
    ax.set_xlim(-42, 34)
    ax.set_xlabel("Relative Lift: Free Delivery vs. Control (%, with 95% CI)")
    ax.set_title("Experiment Summary (Forest Plot): Volume Lift Comes at Severe Margin Destruction", pad=12)
    fig.text(0.5, -0.02, "Grey = not statistically significant at α=0.05 | Teal = positive significant | Red = negative significant. n = 21,098 free delivery vs 20,902 control (SRM p = 0.34).",
             ha="center", fontsize=8, color=SLATE)
    fig.savefig(OUT_DIR / "05_experiment_forest.png")
    plt.close(fig)


def make_m1_traps(r: dict):
    m1 = r["m1_audit"]
    fig, axes = plt.subplots(1, 3, figsize=(12.2, 3.8))

    # 1. Duplicate breakdown
    style_ax(axes[0], "y")
    cats = ["Exact Raw\nDuplicates", "Cross-System /\nSpelling Dups", "Total Dups\nRemoved"]
    vals = [m1["exact_raw_duplicates"], m1["cross_system_or_spelling_duplicates"], m1["total_duplicates_removed"]]
    bars = axes[0].bar(cats, vals, color=[AMBER, RED, NAVY], width=0.58, zorder=3)
    for b, v in zip(bars, vals):
        axes[0].text(b.get_x() + b.get_width()/2, v + 80, f"{v:,}", ha="center", va="bottom", fontsize=8.8, fontweight="bold", color=NAVY)
    axes[0].set_ylim(0, 4450)
    axes[0].set_title("Trap 1: Hidden Duplicates\n(raw drop_duplicates misses 69%)", fontsize=9.8, pad=8)
    axes[0].set_ylabel("Order Rows Removed")

    # 2. UTC -> IST night shift
    style_ax(axes[1], "y")
    cats2 = ["Naive Night\n(No TZ Fix)", "Cleaned Night\n(UTC → IST)"]
    vals2 = [m1["naive_night_orders_without_tz_fix"], 29343]
    bars2 = axes[1].bar(cats2, vals2, color=[RED, TEAL], width=0.52, zorder=3)
    for b, v in zip(bars2, vals2):
        axes[1].text(b.get_x() + b.get_width()/2, v + 600, f"{v:,}", ha="center", va="bottom", fontsize=8.8, fontweight="bold", color=NAVY)
    axes[1].set_ylim(0, 35500)
    axes[1].set_title("Trap 2: Mixed UTC & IST\n(102,224 rows in UTC; 8,769 shift night)", fontsize=9.8, pad=8)
    axes[1].set_ylabel("Delivered Night Orders")

    # 3. +6h Refund Lag
    style_ax(axes[2], "y")
    rt = m1["refund_trap"]
    cats3 = ["Night Order\nRefunds", "Stamped in\nDay (+6h lag)", "Day Refunds\nStamped Night"]
    vals3 = [rt["night_order_refunds"], rt["night_refunds_stamped_day"], rt["day_refunds_stamped_night"]]
    bars3 = axes[2].bar(cats3, vals3, color=[TEAL, AMBER, RED], width=0.58, zorder=3)
    for b, v in zip(bars3, vals3):
        axes[2].text(b.get_x() + b.get_width()/2, v + 70, f"{int(v):,}", ha="center", va="bottom", fontsize=8.8, fontweight="bold", color=NAVY)
    axes[2].set_ylim(0, 3600)
    axes[2].set_title("Trap 3: +6h Refund Lag\n(100% of night refunds look daytime)", fontsize=9.8, pad=8)
    axes[2].set_ylabel("Refund Rows")

    fig.subplots_adjust(wspace=0.36)
    fig.suptitle("Why Data Cleaning Matters: Three Real-World Traps in Zippto's Raw Tables",
                 fontsize=12.5, fontweight="bold", color=NAVY, y=1.04)
    fig.savefig(OUT_DIR / "06_m1_data_traps.png")
    plt.close(fig)


def make_bonus_halo(r: dict):
    tiers = pd.DataFrame(r["bonus_daytime_halo"]["by_night_tier"])
    did = r["bonus_daytime_halo"]["did_day_orders"]
    itt = r["bonus_daytime_halo"]["causal_itt_day_orders"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.8, 4.1))
    style_ax(ax1, "y")
    x = np.arange(len(tiers))
    w = 0.34
    b1 = ax1.bar(x - w/2, tiers["pre_day_orders"], width=w, color=LIGHT_SLATE, label="Pre-Launch (W1–W8)", zorder=3)
    b2 = ax1.bar(x + w/2, tiers["post_day_orders"], width=w, color=TEAL, label="Since Launch (W9–W16)", zorder=3)
    for b in list(b1) + list(b2):
        ax1.text(b.get_x() + b.get_width()/2, b.get_height() + 0.05, f"{b.get_height():.2f}", ha="center", va="bottom", fontsize=8)
    ax1.set_xticks(x)
    ax1.set_xticklabels([f"{s}\n(n={u:,})" for s, u in zip(tiers["segment"], tiers["users"])], fontsize=8.5)
    ax1.set_ylabel("Avg Day Orders per User (8 weeks)")
    ax1.set_ylim(0, 4.35)
    ax1.set_title("Day Orders Pre vs. Post Launch by Night Usage", pad=10)
    ax1.legend(loc="lower right", fontsize=8, frameon=True, facecolor="white", edgecolor=GRID)

    style_ax(ax2, "x")
    labels = ["DiD: Night vs. Non-Night\n(Post − Pre Δ Day Orders)", "Causal ITT: Free vs. Control\n(Post Day Orders / User)"]
    ests = [did["diff"], itt["diff"]]
    err_lo = [did["diff"] - did["ci_95_low"], itt["diff"] - itt["ci_95_low"]]
    err_hi = [did["ci_95_high"] - did["diff"], itt["ci_95_high"] - itt["diff"]]
    ps = [did["p_value"], itt["p_value"]]
    ax2.axvline(0, color=NAVY, linestyle="--", linewidth=1.2)
    for i, (e, lo, hi, p) in enumerate(zip(ests, err_lo, err_hi, ps)):
        ax2.errorbar(e, i, xerr=[[lo], [hi]], fmt="o", color=LIGHT_SLATE, ecolor=SLATE, elinewidth=2.5, capsize=5, markersize=9, zorder=4)
        ax2.text(e, i + 0.16, f"{e:+.3f} orders/user  (p = {p:.3f}, NS)", ha="center", va="bottom", fontsize=8.4, fontweight="bold", color=SLATE)
    ax2.set_yticks([0, 1])
    ax2.set_yticklabels(labels, fontsize=9)
    ax2.set_ylim(-0.6, 1.65)
    ax2.set_xlim(-0.18, 0.18)
    ax2.set_xlabel("Incremental Day Orders per User (8 Weeks, 95% CI)")
    ax2.set_title("Bonus Check: No Evidence of a Daytime Halo Effect", pad=10)

    fig.suptitle("Do Night Users Order More During the Day? No — Daytime Orders Are Flat (p > 0.08)",
                 fontsize=12.2, fontweight="bold", color=NAVY, y=1.03)
    fig.savefig(OUT_DIR / "07_bonus_halo_did.png")
    plt.close(fig)


def make_bonus_forecast(r: dict):
    fc = r["bonus_forecast"]
    hist = pd.DataFrame(fc["history_daily"])
    hist["dt"] = pd.to_datetime(hist["date"])
    pred = pd.DataFrame(fc["forecast_daily"])
    pred["dt"] = pd.to_datetime(pred["date"])

    fig, ax = plt.subplots(figsize=(12.2, 4.4))
    style_ax(ax, "y")

    ax.plot(hist["dt"], hist["night_orders"], color=NAVY, linewidth=1.8, marker="o", markersize=3, label="Actual Night Orders (W9–W16)")
    ax.plot(pred["dt"], pred["forecast_orders"], color=TEAL, linewidth=2.2, linestyle="--", marker="o", markersize=3, label="Holt-Winters Forecast (W17–W20)")
    ax.fill_between(pred["dt"], pred["low_95"], pred["high_95"], color=TEAL, alpha=0.14, label="95% Prediction Interval")
    ax.fill_between(pred["dt"], pred["low_80"], pred["high_80"], color=TEAL, alpha=0.25, label="80% Prediction Interval")
    ax.axvline(pd.Timestamp("2026-11-22 12:00"), color=RED, linestyle=":", linewidth=1.5, label="Forecast Horizon Start")

    # Add breakeven capacity line (16 stores * 37.2 = 595/night)
    ax.axhline(16 * 37.2, color=GREEN, linestyle="-.", linewidth=1.3, alpha=0.8, label="16-Store Breakeven @ ₹25 Fee (595/night)")

    ax.set_ylabel("Daily Delivered Night Orders (All 4 Cities)")
    ax.set_ylim(380, 690)
    ax.set_title(
        f"4-Week Night Demand Forecast: {fc['total_forecast_4wk_orders']:,.0f} Orders (vs. {fc['avg_recent_4wk_orders']:,.0f} Prior 4 Wks; Backtest MAPE = {fc['backtest_14d']['hw_mape_pct']:.2f}%)",
        pad=11
    )
    ax.legend(loc="lower left", fontsize=7.9, frameon=True, facecolor="white", edgecolor=GRID, ncol=2)
    fig.autofmt_xdate()
    fig.savefig(OUT_DIR / "08_bonus_forecast.png")
    plt.close(fig)


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    r = json.loads(RES_PATH.read_text(encoding="utf-8"))
    make_unit_econ_waterfall(r)
    make_cm_by_hour(r)
    make_city_breakeven(r)
    make_experiment_novelty(r)
    make_experiment_forest(r)
    make_m1_traps(r)
    make_bonus_halo(r)
    make_bonus_forecast(r)
    print(f"[OK] Generated 8 high-DPI charts in {OUT_DIR}")


if __name__ == "__main__":
    main()
