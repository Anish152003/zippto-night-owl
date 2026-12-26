"""Build polished HTML + headless Chrome PDFs:
1. outputs/zippto_cfo_memo.pdf  (Strictly 1 page — M6 Executive Decision Memo)
2. outputs/zippto_full_report.pdf (Comprehensive M1-M7 + Bonus Analytical Report)
"""
from __future__ import annotations

import base64
import html
import json
import subprocess
from pathlib import Path
from pypdf import PdfReader, PdfWriter

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "outputs"
CHART_DIR = OUT_DIR / "charts"
RES_PATH = OUT_DIR / "results.json"

CHROME_PATHS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]


def find_browser() -> str:
    for p in CHROME_PATHS:
        if Path(p).exists():
            return p
    raise FileNotFoundError("Neither Chrome nor Edge found for PDF rendering.")


def img_b64(fname: str) -> str:
    data = (CHART_DIR / fname).read_bytes()
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


def render_pdf(html_path: Path, pdf_path: Path) -> None:
    browser = find_browser()
    cmd = [
        browser,
        "--headless=new",
        "--disable-gpu",
        "--no-sandbox",
        "--no-pdf-header-footer",
        f"--print-to-pdf={pdf_path}",
        html_path.as_uri(),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if res.returncode != 0 or not pdf_path.exists():
        raise RuntimeError(f"PDF render failed ({res.returncode}): {res.stderr}")
    print(f"[OK] Rendered PDF: {pdf_path} ({pdf_path.stat().st_size:,} bytes)")


def build_cfo_memo(r: dict) -> str:
    chart_nov = img_b64("04_experiment_novelty.png")
    chart_city = img_b64("03_city_economics_breakeven.png")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Zippto Night Owl — CFO Decision Memo</title>
<style>
  @page {{ size: A4 portrait; margin: 11mm 13mm 11mm 13mm; }}
  * {{ box-sizing: border-box; }}
  body {{
    font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
    color: #0F172A; font-size: 8.6pt; line-height: 1.38; margin: 0; padding: 0;
  }}
  .header {{
    border-bottom: 2.5px solid #0F172A; padding-bottom: 6px; margin-bottom: 9px;
    display: flex; justify-content: space-between; align-items: flex-end;
  }}
  .brand {{ font-size: 16pt; font-weight: 800; letter-spacing: -0.4px; color: #0F172A; }}
  .brand span {{ color: #0D9488; }}
  .meta {{ text-align: right; font-size: 7.4pt; color: #475569; line-height: 1.35; }}
  .memo-grid {{
    display: grid; grid-template-columns: 1fr 1fr; gap: 2px 18px;
    background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 5px;
    padding: 6px 10px; margin-bottom: 9px; font-size: 8pt;
  }}
  .decision-box {{
    background: #0F172A; color: #F8FAFC; border-left: 5px solid #0D9488;
    border-radius: 5px; padding: 8px 12px; margin-bottom: 9px;
  }}
  .decision-box .tag {{ color: #5EEAD4; font-size: 7pt; font-weight: 700; text-transform: uppercase; letter-spacing: 0.8px; }}
  .decision-box .title {{ font-size: 10.6pt; font-weight: 700; margin: 2px 0 3px 0; color: #FFFFFF; }}
  .decision-box p {{ margin: 0; font-size: 8pt; color: #E2E8F0; }}
  .kpi-strip {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 7px; margin-bottom: 9px; }}
  .kpi {{ border: 1px solid #E2E8F0; border-radius: 5px; padding: 5px 8px; background: #FFFFFF; }}
  .kpi .lbl {{ font-size: 6.7pt; text-transform: uppercase; color: #64748B; font-weight: 700; letter-spacing: 0.3px; }}
  .kpi .val {{ font-size: 11.5pt; font-weight: 800; color: #0F172A; margin-top: 1px; }}
  .kpi .val.red {{ color: #DC2626; }}
  .kpi .val.teal {{ color: #0D9488; }}
  .kpi .sub {{ font-size: 6.8pt; color: #64748B; }}
  h2 {{
    font-size: 9.2pt; font-weight: 800; color: #0F172A; margin: 8px 0 4px 0;
    border-bottom: 1px solid #CBD5E1; padding-bottom: 2px; text-transform: uppercase; letter-spacing: 0.4px;
  }}
  ul.evidence {{ margin: 3px 0 6px 0; padding-left: 15px; }}
  ul.evidence li {{ margin-bottom: 4px; }}
  .charts-row {{ display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin: 6px 0 8px 0; }}
  .chart-card {{ border: 1px solid #E2E8F0; border-radius: 4px; padding: 4px; background: #fff; }}
  .chart-card img {{ width: 100%; height: auto; display: block; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 7.5pt; margin: 3px 0 6px 0; }}
  th {{ background: #F1F5F9; color: #0F172A; font-weight: 700; text-align: left; padding: 4px 6px; border-bottom: 1.5px solid #CBD5E1; }}
  td {{ padding: 3.5px 6px; border-bottom: 1px solid #E2E8F0; }}
  td.num, th.num {{ text-align: right; white-space: nowrap; }}
  .pos {{ color: #059669; font-weight: 700; }}
  .neg {{ color: #DC2626; font-weight: 700; }}
  .two-col {{ display: grid; grid-template-columns: 1.15fr 0.85fr; gap: 10px; }}
  .risk-box {{ background: #FFFBEB; border: 1px solid #FDE68A; border-left: 3.5px solid #D97706; border-radius: 4px; padding: 6px 9px; font-size: 7.5pt; }}
  .risk-box ul {{ margin: 2px 0 0 0; padding-left: 13px; }}
  .risk-box li {{ margin-bottom: 2.5px; }}
  .footer {{ margin-top: 6px; border-top: 1px solid #CBD5E1; padding-top: 3px; font-size: 6.7pt; color: #64748B; display: flex; justify-content: space-between; }}
</style>
</head>
<body>
  <div class="header">
    <div class="brand">Zippto <span>Night Owl</span> — CFO Memo</div>
    <div class="meta">CONFIDENTIAL · DECISION MEMORANDUM<br>Data Window: W1–W16 (3 Aug – 22 Nov 2026) · IST Normalized</div>
  </div>

  <div class="memo-grid">
    <div><b>To:</b> Chief Financial Officer &amp; VP Growth</div>
    <div><b>Date:</b> 26 December 2026</div>
    <div><b>From:</b> Data Analytics Team</div>
    <div><b>Scope:</b> 316,981 delivered orders · 29,343 night orders · 42,000 users</div>
  </div>

  <div class="decision-box">
    <div class="tag">Recommended Decision</div>
    <div class="title">RESTRUCTURE &amp; KEEP NIGHT DELIVERY — End Free Delivery, Consolidate GUR &amp; HYD Stores, Gate NIGHT15</div>
    <p>Neither killing Nights nor keeping the current subsidy is optimal. <b>82.1% of night losses (−₹518.5k of −₹631.5k)</b> stem from the free-delivery cohort whose lift has vanished by Week 16. Restoring the <b>₹25 night fee</b>, keeping 4 stores each in <b>Bengaluru &amp; Mumbai</b>, and consolidating <b>Gurugram &amp; Hyderabad from 4 → 2 night hubs</b> swings Night Owl from <b>−₹631.5k/8 wks (−₹4.1M/yr)</b> to <b>+₹145k to +₹273k/8 wks (+₹0.9M to +₹1.8M/yr)</b>.</p>
  </div>

  <div class="kpi-strip">
    <div class="kpi"><div class="lbl">Night CM / Order</div><div class="val red">−₹21.52</div><div class="sub">Control −₹8.31 · Free −₹32.91</div></div>
    <div class="kpi"><div class="lbl">8-Wk Night Loss</div><div class="val red">−₹631.5k</div><div class="sub">Free: −₹518.5k (82.1%)</div></div>
    <div class="kpi"><div class="lbl">Free Delivery Lift (W16)</div><div class="val">−0.03%</div><div class="sub">Down from +36.6% in W9 (p=0.99)</div></div>
    <div class="kpi"><div class="lbl">Night Repeat Rate</div><div class="val teal">85.7%</div><div class="sub">Control buyers: 83.3% repeat</div></div>
  </div>

  <h2>Three Pieces of Evidence</h2>
  <ul class="evidence">
    <li><b>1. Free delivery burns margin without building lasting or new demand (Growth is half-right on habit, wrong on subsidy).</b> Across 42,000 randomized users (SRM p=0.34), waiving the ₹25 fee lifted total 8-week night orders/user by <b>+14.86%</b> (0.747 vs 0.650, p&lt;0.001), but delivered <b>zero first-time conversion lift</b> (21.53% vs 21.18%, p=0.38). Worse, the weekly lift decayed sharply at <b>−4.26 pp/week (R²=0.81, p=0.002)</b> — collapsing from <b>+36.6% in W9 to −0.03% in W16</b> — while slashing variable CM/user by <b>−31.0%</b> (₹27.82 vs ₹40.30, p&lt;0.001) and costing ₹393.9k in waived fees.</li>
    <li><b>2. The structural loss is a dark-store utilization problem in two cities — not a broken model.</b> At ₹25 delivery fee (control), every night order earns <b>₹61.99 variable CM before fixed store cost</b> (₹2,300/store-night). Breakeven is <b>37.2 orders/store-night</b>. <b>Bengaluru (45.0 o/sn)</b> and <b>Mumbai (40.1 o/sn)</b> already exceed breakeven. By contrast, <b>Gurugram (23.4 o/sn)</b> and <b>Hyderabad (22.6 o/sn)</b> sit 38% below breakeven and generate <b>83.8% of total night losses (−₹529.3k)</b>. Meanwhile, <b>night repeat rate is 85.7%</b> (83.3% even among paying control users), proving genuine product-market fit.</li>
    <li><b>3. No daytime halo offsets night losses, and NIGHT15 compounds cash burn.</b> Growth's habit thesis does not spill over into daytime orders: Difference-in-Differences shows <b>−0.053 day orders/user</b> (p=0.09) and the randomized ITT confirms <b>+0.033 day orders/user</b> (p=0.28). Separately, <b>NIGHT15</b> (5,317 orders, avg ₹59.82 discount) cuts variable CM/order from ₹51.21 to ₹37.41. Night refunds (2.72% vs 1.81% day) and cancellations (4.10% vs 2.49%) add friction.</li>
  </ul>

  <div class="charts-row">
    <div class="chart-card"><img src="{chart_nov}" alt="Experiment Novelty Decay"></div>
    <div class="chart-card"><img src="{chart_city}" alt="City Night Economics"></div>
  </div>

  <div class="two-col">
    <div>
      <h2>8-Week P&amp;L Scenarios (Night Window)</h2>
      <table>
        <tr><th>Scenario</th><th class="num">Stores</th><th class="num">8-Wk CM</th><th class="num">Annualized</th></tr>
        <tr><td>Status Quo (50% free, 16 stores)</td><td class="num">4/4/4/4</td><td class="num neg">−₹631,513</td><td class="num neg">−₹4.10M</td></tr>
        <tr><td>End Free Delivery only (₹25 fee)</td><td class="num">4/4/4/4</td><td class="num neg">−₹241,608</td><td class="num neg">−₹1.57M</td></tr>
        <tr><td><b>Recommended: ₹25 + 4/4/2/2 (80% G/H vol)</b></td><td class="num"><b>4/4/2/2</b></td><td class="num pos"><b>+₹144,945</b></td><td class="num pos"><b>+₹0.94M</b></td></tr>
        <tr><td><b>+ Sunset NIGHT15 (80% G/H vol)</b></td><td class="num"><b>4/4/2/2</b></td><td class="num pos"><b>+₹210,413</b></td><td class="num pos"><b>+₹1.37M</b></td></tr>
        <tr><td>Upside: ₹25 + 4/4/2/2 (100% vol kept)</td><td class="num">4/4/2/2</td><td class="num pos">+₹272,992</td><td class="num pos">+₹1.77M</td></tr>
      </table>
      <p style="font-size:6.9pt;color:#475569;margin:2px 0 0 0;"><i>Immediate 30-day actions:</i> (1) Roll off free delivery next Monday; keep control cohort's ₹25 fee. (2) Pilot 2-hub consolidation in GUR &amp; HYD for 4 weeks. (3) Gate NIGHT15 to ≥₹550 baskets.</p>
    </div>
    <div class="risk-box">
      <b style="color:#92400E;font-size:7.8pt;text-transform:uppercase;letter-spacing:0.3px;">Key Risks &amp; Mitigations</b>
      <ul>
        <li><b>SLA degradation on 2-hub model:</b> Wider delivery radii in GUR/HYD could erode night on-time % (80.3% today) and lift cancellations (4.1%). <i>Mitigation:</i> expand promise to 15 min &amp; track SLA weekly.</li>
        <li><b>Demand shock from ending ₹0 fee:</b> W16 shows −0.03% lift, but a small price-sensitive cohort could churn. <i>Mitigation:</i> monitor W17–W18 control vs former-free retention; test targeted win-back only at ₹550+ AOV.</li>
        <li><b>Refund cost accounting:</b> Headline CM excludes supplier-uncovered refund write-offs (2.72% night GMV). Worst-case full absorption deepens CM by ₹12.92/order — reinforces raising fee / basket floor.</li>
        <li><b>No demand growth tailwind:</b> 4-wk forecast projects 13,433 orders (−5.9% vs W13–16), so fixed-cost discipline matters more than subsidy expansion.</li>
      </ul>
    </div>
  </div>

  <div class="footer">
    <span>Zippto Night Owl Analytics · Reproducible DuckDB SQL Pipeline (<code>sql/01_clean_and_model.sql</code>)</span>
    <span>Full report (M1–M7 + Q1–Q12 SQL + Bonus) &amp; Streamlit dashboard included in repository</span>
  </div>
</body>
</html>"""


def build_full_report(r: dict) -> str:
    m1 = r["m1_audit"]
    rt = m1["refund_trap"]
    exp = r["experiment"]
    halo = r["bonus_daytime_halo"]
    fc = r["bonus_forecast"]
    sql_q = r["questions"]

    # Helper to format Q answers concisely
    q2r = sql_q["Q2"]["rows"]
    q3r = sql_q["Q3"]["rows"][0]
    q4r = {x["day_night"]: x for x in sql_q["Q4"]["rows"]}
    q5r = {x["day_night"]: x for x in sql_q["Q5"]["rows"]}
    q6r = {x["day_night"]: x for x in sql_q["Q6"]["rows"]}
    q7r = sql_q["Q7"]["rows"]
    q8r = sql_q["Q8"]["rows"][0]
    q9r = {x["day_night"]: x for x in sql_q["Q9"]["rows"]}
    q10r = sql_q["Q10"]["rows"][0]
    q11r = sql_q["Q11"]["rows"][0]
    q12r = {x["experiment_group"]: x for x in sql_q["Q12"]["rows"]}

    q_meta = [
        ("Q1", "How many delivered orders are there after cleaning (all 16 weeks)?", f"<b>{sql_q['Q1']['rows'][0]['delivered_orders_all_16_weeks']:,}</b> delivered orders"),
        ("Q2", "Net GMV (GMV minus refunds) by city since launch, ranked.", "; ".join([f"{x['city_rank']}. {x['city']} (₹{x['net_gmv']:,.2f})" for x in q2r])),
        ("Q3", "Share of orders since launch that are night orders (%).", f"<b>{q3r['night_order_share_pct']:.2f}%</b> ({int(q3r['night_orders']):,} / {int(q3r['total_orders_since_launch']):,})"),
        ("Q4", "Average order value (GMV) of night and day orders since launch.", f"Night: <b>₹{q4r['Night']['aov_gmv']:,.2f}</b> · Day: <b>₹{q4r['Day']['aov_gmv']:,.2f}</b>"),
        ("Q5", "On-time % (delivered within promised min) for night & day since launch.", f"Night: <b>{q5r['Night']['on_time_pct']:.2f}%</b> · Day: <b>{q5r['Day']['on_time_pct']:.2f}%</b>"),
        ("Q6", "CM per order for night and day since launch (incl. 0-order store-nights).", f"Night: <b>₹{q6r['Night']['contribution_margin_per_order']:,.2f}</b> · Day: <b>₹{q6r['Day']['contribution_margin_per_order']:,.2f}</b>"),
        ("Q7", "Which city has the most negative CM per night order?", f"<b>{q7r[0]['city']}</b> (₹{q7r[0]['contribution_margin_per_order']:,.2f}/ord) — full rank: " + ", ".join([f"{x['city']} ₹{x['contribution_margin_per_order']:,.2f}" for x in q7r])),
        ("Q8", "Night repeat rate (% of night customers with ≥2 orders since launch).", f"<b>{q8r['night_repeat_rate_pct']:.2f}%</b> ({int(q8r['repeat_night_customers']):,} / {int(q8r['night_customers']):,})"),
        ("Q9", "Refund rate (refunded GMV as % of GMV) for night & day since launch.", f"Night: <b>{q9r['Night']['refund_rate_gmv_pct']:.2f}%</b> · Day: <b>{q9r['Day']['refund_rate_gmv_pct']:.2f}%</b>"),
        ("Q10", "How many duplicate order rows did you remove?", f"<b>{q10r['duplicates_removed_total']:,}</b> ({q10r['exact_raw_duplicates']:,} exact raw + {q10r['cross_system_or_spelling_duplicates']:,} cross-system/spelling)"),
        ("Q11", "How many raw rows have timestamps stamped in UTC?", f"<b>{int(q11r['utc_rows_z_suffix']):,}</b> raw rows ({q11r['utc_share_pct']:.2f}%, all legacy_pos)"),
        ("Q12", "Experiment: night orders/assigned user (free vs control) and % lift.", f"Free: <b>{q12r['free_delivery']['night_orders_per_assigned_user']:.4f}</b> · Ctrl: <b>{q12r['control']['night_orders_per_assigned_user']:.4f}</b> · Lift: <b>+{q12r['free_delivery']['lift_pct_free_vs_control']:.2f}%</b>"),
    ]

    ans_rows_html = "".join(
        f"<tr><td><b>{qid}</b></td><td>{html.escape(qtext)}</td><td>{ans}</td></tr>"
        for qid, qtext, ans in q_meta
    )

    sql_appendix_html = "".join(
        f"<div class='sql-block'><div class='sql-title'>{qid}: {html.escape(qtext)}</div>"
        f"<pre>{html.escape(sql_q[qid]['sql'])}</pre></div>"
        for qid, qtext, _ in q_meta
    )

    city_map_rows = "".join(
        f"<tr><td><code>{html.escape(repr(x['city_raw'])[1:-1])}</code></td><td>{x['city_clean']}</td><td class='num'>{x['raw_rows']:,}</td></tr>"
        for x in m1["city_mapping"]
    )

    ue_dn = {x["day_night"]: x for x in r["unit_economics"]["day_vs_night"]}
    ue_grp = {x["experiment_group"]: x for x in r["unit_economics"]["night_by_experiment_group"]}

    exp_table_rows = ""
    for m in exp["itt_metrics"] + exp["conditional_metrics"] + exp["order_level_metrics"][:1]:
        is_rate = "treatment_rate" in m
        tv = m["treatment_rate"] * 100 if is_rate else m["treatment_mean"]
        cv = m["control_rate"] * 100 if is_rate else m["control_mean"]
        lo = m["ci_95_low_pp"] if is_rate else m["ci_95_low"]
        hi = m["ci_95_high_pp"] if is_rate else m["ci_95_high"]
        p_txt = "< 0.001" if m["p_value"] < 0.001 else f"{m['p_value']:.4f}"
        unit = " pp" if is_rate else ""
        exp_table_rows += (
            f"<tr><td>{html.escape(m['metric'])}</td>"
            f"<td class='num'>{f'{tv:.2f}%' if is_rate else f'{tv:,.4f}'}</td>"
            f"<td class='num'>{f'{cv:.2f}%' if is_rate else f'{cv:,.4f}'}</td>"
            f"<td class='num'>{m['lift_pct']:+.2f}%</td>"
            f"<td class='num'>[{lo:+.3f}{unit}, {hi:+.3f}{unit}]</td>"
            f"<td class='num'>{p_txt}</td></tr>"
        )

    fc_rows = "".join(
        f"<tr><td>Week {x['week_num']}</td><td>{x['week_start']} to {x['week_end']}</td>"
        f"<td class='num'><b>{x['forecast_orders']:,.0f}</b></td>"
        f"<td class='num'>{x['forecast_orders_per_store_night']:.1f}</td>"
        f"<td class='num'>[{x['low_95']:,.0f}, {x['high_95']:,.0f}]</td></tr>"
        for x in fc["forecast_weekly"]
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Zippto Night Owl — Full Analytics Report</title>
<style>
  @page {{ size: A4 portrait; margin: 14mm 14mm 16mm 14mm; }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: 'Segoe UI', system-ui, sans-serif; color: #0F172A; font-size: 9pt; line-height: 1.46; margin: 0; }}
  .cover {{
    background: linear-gradient(135deg, #0F172A 0%, #1E293B 100%);
    color: #F8FAFC; padding: 38px 34px; border-radius: 10px; margin-bottom: 18px;
    border-left: 8px solid #0D9488;
  }}
  .cover .kicker {{ color: #5EEAD4; font-size: 8.5pt; font-weight: 700; text-transform: uppercase; letter-spacing: 1.2px; }}
  .cover h1 {{ font-size: 24pt; margin: 8px 0 8px 0; line-height: 1.15; letter-spacing: -0.5px; }}
  .cover p {{ color: #CBD5E1; font-size: 10.2pt; margin: 0 0 18px 0; max-width: 92%; }}
  .cover-stats {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-top: 14px; }}
  .cover-stat {{ background: rgba(255,255,255,0.08); border: 1px solid rgba(255,255,255,0.14); border-radius: 6px; padding: 10px; }}
  .cover-stat .v {{ font-size: 15pt; font-weight: 800; color: #5EEAD4; }}
  .cover-stat .l {{ font-size: 7.4pt; color: #E2E8F0; text-transform: uppercase; letter-spacing: 0.4px; margin-top: 2px; }}
  h2 {{
    font-size: 12.5pt; color: #0F172A; border-bottom: 2px solid #0D9488;
    padding-bottom: 4px; margin: 18px 0 8px 0; page-break-after: avoid;
  }}
  h3 {{ font-size: 10pt; color: #0F766E; margin: 12px 0 5px 0; page-break-after: avoid; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 8pt; margin: 7px 0 12px 0; page-break-inside: auto; }}
  tr {{ page-break-inside: avoid; }}
  th {{ background: #0F172A; color: #F8FAFC; padding: 6px 7px; text-align: left; font-weight: 600; }}
  td {{ padding: 5px 7px; border-bottom: 1px solid #E2E8F0; vertical-align: top; }}
  tr:nth-child(even) td {{ background: #F8FAFC; }}
  td.num, th.num {{ text-align: right; white-space: nowrap; }}
  .img-wrap {{ margin: 9px 0 12px 0; border: 1px solid #E2E8F0; border-radius: 6px; padding: 6px; background: #FFF; page-break-inside: avoid; }}
  .img-wrap img {{ width: 100%; height: auto; display: block; }}
  .callout {{
    background: #F0FDFA; border: 1px solid #99F6E4; border-left: 4px solid #0D9488;
    border-radius: 5px; padding: 9px 12px; margin: 9px 0; font-size: 8.6pt; page-break-inside: avoid;
  }}
  .callout-warn {{
    background: #FEF2F2; border: 1px solid #FECACA; border-left: 4px solid #DC2626;
    border-radius: 5px; padding: 9px 12px; margin: 9px 0; font-size: 8.6pt; page-break-inside: avoid;
  }}
  .page-break {{ page-break-before: always; }}
  .sql-block {{ margin: 6px 0 10px 0; page-break-inside: avoid; }}
  .sql-title {{ font-size: 8pt; font-weight: 700; color: #0F172A; margin-bottom: 2px; }}
  pre {{
    background: #0F172A; color: #E2E8F0; padding: 7px 9px; border-radius: 5px;
    font-family: Consolas, 'Courier New', monospace; font-size: 6.4pt; line-height: 1.32;
    white-space: pre-wrap; margin: 0;
  }}
  code {{ background: #F1F5F9; padding: 1px 4px; border-radius: 3px; font-size: 7.6pt; }}
  .grid-2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }}
  .footer-note {{ font-size: 7.5pt; color: #64748B; margin-top: 14px; border-top: 1px solid #CBD5E1; padding-top: 6px; }}
</style>
</head>
<body>

  <div class="cover">
    <div class="kicker">India AI Open · Round 2 · Data Analyst (Build)</div>
    <h1>Zippto Night Owl:<br>Unit Economics, Experiment &amp; Strategy</h1>
    <p>Settling the CFO vs. Growth debate with 16 weeks of cleaned, IST-normalized DuckDB SQL data across 316,981 delivered orders, 42,000 randomized users, and 4 cities.</p>
    <div class="cover-stats">
      <div class="cover-stat"><div class="v">−₹21.52</div><div class="l">Night CM / Order</div></div>
      <div class="cover-stat"><div class="v">−₹631.5k</div><div class="l">8-Wk Night Loss</div></div>
      <div class="cover-stat"><div class="v">−0.03%</div><div class="l">W16 Free-Deliv Lift</div></div>
      <div class="cover-stat"><div class="v">+₹145–273k</div><div class="l">Restructured 8-Wk CM</div></div>
    </div>
  </div>

  <div class="callout">
    <b>Executive Verdict:</b> <b>RESTRUCTURE &amp; KEEP</b> midnight-to-4 AM delivery — do not kill it, and do not keep subsidizing it.
    (1) End free delivery immediately (restore ₹25 fee): 82.1% of night losses come from the free-delivery arm whose lift decayed from +36.6% in W9 to −0.03% in W16.
    (2) Keep 4 night-enabled stores each in Bengaluru (45.0 orders/store-night) and Mumbai (40.1 o/sn), both above ₹25-fee breakeven (~37.2 o/sn).
    (3) Consolidate Gurugram (23.4 o/sn) and Hyderabad (22.6 o/sn) from 4 → 2 night hubs.
    (4) Gate <code>NIGHT15</code> promo (avg ₹59.82 discount) to baskets ≥ ₹550.
  </div>

  <h3>Report Contents</h3>
  <table>
    <tr><th style="width:16%">Section</th><th style="width:58%">Contents</th><th style="width:26%">Requirement</th></tr>
    <tr><td><b>CFO Memo</b></td><td>Standalone 1-page executive decision memo embedded immediately after this cover (also saved separately as <code>outputs/zippto_cfo_memo.pdf</code>)</td><td><b>M6</b> (Page 2)</td></tr>
    <tr><td><b>Data Quality</b></td><td>Cleaning funnel, 13 → 4 city mapping, hidden duplicates, UTC→IST shift &amp; +6h refund lag</td><td><b>M1</b></td></tr>
    <tr><td><b>Unit Economics</b></td><td>Day vs. Night &amp; experiment waterfalls, hourly margin curve, city breakeven &amp; promo impact</td><td><b>M2</b></td></tr>
    <tr><td><b>12 Questions</b></td><td>Complete answer table for Q1–Q12 with exact DuckDB SQL queries</td><td><b>M3</b> (+ Appendix A)</td></tr>
    <tr><td><b>Experiment</b></td><td>SRM, covariate balance, ITT &amp; conditional CIs, forest plot &amp; weekly novelty decay</td><td><b>M4</b></td></tr>
    <tr><td><b>Bonus Insights</b></td><td>Daytime halo check (DiD &amp; causal ITT) and 4-week Holt-Winters night demand forecast</td><td><b>Bonus</b></td></tr>
    <tr><td><b>AI Judgment &amp; BI</b></td><td>Verification checks, real UTC→IST bug caught, and 6-tab Streamlit dashboard overview</td><td><b>M5 &amp; M7</b></td></tr>
  </table>

  <div class="callout" style="background:#F8FAFC;border-color:#CBD5E1;border-left-color:#0F172A;margin-top:14px;">
    <b>Dataset &amp; Reproducibility:</b> 340,249 raw rows → 316,981 cleaned delivered orders (173,726 since launch, 29,343 night orders) across 16 weeks (3 Aug – 22 Nov 2026 IST), 4 cities, 28 stores (16 night-enabled), and 42,000 randomized users. All code, DuckDB SQL scripts, Jupyter notebook, and the interactive Streamlit dashboard live in this repository.
  </div>

  <div class="page-break"></div>

  <h2>M1 · Data Quality Audit &amp; Real-World Traps</h2>
  <p>We built a reproducible DuckDB SQL ETL pipeline (<code>sql/01_clean_and_model.sql</code>) preserving raw columns verbatim for auditability before standardization. Every issue, row count, and impact is summarized below.</p>

  <table>
    <tr><th>Issue</th><th class="num">Raw Rows Affected</th><th class="num">Rows Removed / Changed</th><th>Fix Applied</th><th>Impact If Missed</th></tr>
    <tr><td><b>Hidden Duplicates</b></td><td class="num">3,702 dup rows</td><td class="num">−3,702 rows</td><td>Dedup on <code>(order_id, status)</code> <i>after</i> normalizing city &amp; TZ</td><td>Raw <code>drop_duplicates()</code> catches only 1,133 exact dups, missing 2,569 cross-system/spelling dups (69%)!</td></tr>
    <tr><td><b>Mixed UTC &amp; IST Timestamps</b></td><td class="num">{m1['utc_rows_raw']:,} UTC rows</td><td class="num">102,224 converted</td><td>Pinned <code>VARCHAR</code> on load; shifted <code>legacy_pos</code>/<code>Z</code> by +05:30 to IST</td><td>8,769 delivered night orders drop out of 00–04 IST; 171 cross the Sept 28 launch boundary!</td></tr>
    <tr><td><b>City Spelling Variants</b></td><td class="num">{m1['city_spelling_rows_standardized']:,} messy rows</td><td class="num">13 → 4 cities</td><td>Trim, lowercase &amp; canonical <code>CASE WHEN</code> mapping (0 FK mismatches)</td><td>Splits city GMV, store cost allocation &amp; rankings across 13 fragments.</td></tr>
    <tr><td><b>QA / Test Orders</b></td><td class="num">{m1['test_rows_raw']:,} raw ({m1['test_rows_dups']} dups)</td><td class="num">−{m1['test_rows_unique_removed']:,} unique rows</td><td>Filter <code>NOT is_test</code> (matches <code>C_TEST_QA</code>, <code>T*</code>, ₹1.00 GMV 100%)</td><td>Deflates AOV, distorts conversion &amp; on-time SLAs with fake ₹1 orders.</td></tr>
    <tr><td><b>Refunds (+6h Lag &amp; Neg. Rows)</b></td><td class="num">10,005 refund rows</td><td class="num">Joined to parent</td><td>Strip <code>-R</code> from <code>order_id</code>; attribute refund to original order's timestamp</td><td>ALL {int(rt['night_order_refunds']):,} night refunds are stamped daytime (+6h lag), while {int(rt['day_refunds_stamped_night']):,} evening refunds look nighttime!</td></tr>
    <tr><td><b>Cancelled Orders</b></td><td class="num">8,661 unique</td><td class="num">Excluded from GMV</td><td>Retained in <code>orders_clean</code>; excluded from delivered analytics</td><td>Night cancel rate is 4.10% vs 2.49% day (1.65× higher friction).</td></tr>
  </table>

  <div class="img-wrap"><img src="{img_b64('06_m1_data_traps.png')}" alt="Three Data Cleaning Traps"></div>

  <div class="grid-2">
    <div>
      <h3>Cleaning Waterfall (orders.csv)</h3>
      <table>
        <tr><th>Stage</th><th class="num">Row Count</th><th class="num">Δ</th></tr>
        <tr><td>Raw <code>orders.csv</code></td><td class="num">340,249</td><td class="num">—</td></tr>
        <tr><td>After deduplication <code>(order_id, status)</code></td><td class="num">336,547</td><td class="num">−3,702</td></tr>
        <tr><td>After test-order removal</td><td class="num">335,647</td><td class="num">−900</td></tr>
        <tr><td><b>Delivered orders (primary fact table)</b></td><td class="num"><b>316,981</b></td><td class="num">−18,666*</td></tr>
      </table>
      <p style="font-size:7.2pt;color:#475569;margin-top:0;">*10,005 <code>REFUNDED</code> rows joined back as refund attributes on parent orders; 8,661 <code>CANCELLED</code> excluded from GMV. Store, customer &amp; rider city mismatches post-cleaning: <b>0</b>.</p>
    </div>
    <div>
      <h3>City Normalization Audit (13 → 4)</h3>
      <table style="font-size:7pt;">
        <tr><th>Raw Spelling</th><th>Canonical City</th><th class="num">Raw Rows</th></tr>
        {city_map_rows}
      </table>
    </div>
  </div>

  <div class="page-break"></div>

  <h2>M2 · Unit Economics: Are Night Orders Margin-Positive?</h2>
  <p>Per <code>cost_sheet.json</code>, <b>Net Revenue = 22% × (GMV − Discount) + Delivery Fee</b>. Rider cost is <b>₹58</b> (00–04 IST), <b>₹42</b> (04–06, 22–24), and <b>₹34</b> (06–22). Packaging is <b>₹7/order</b>. Fixed night store cost is <b>₹2,300/store-night</b> across all 16 night-enabled stores × 56 nights = <b>896 store-nights (₹2,060,800 exact)</b>. Zero store-nights had 0 orders (min 10, median 31, max 66), though the SQL uses a full <code>CROSS JOIN</code> calendar spine for complete generality.</p>

  <div class="img-wrap"><img src="{img_b64('01_unit_econ_waterfall.png')}" alt="Unit Economics Waterfall"></div>

  <table>
    <tr><th>Segment (Since Launch)</th><th class="num">Orders</th><th class="num">AOV (₹)</th><th class="num">Disc.</th><th class="num">Fee</th><th class="num">Net Rev</th><th class="num">Rider</th><th class="num">Pkg</th><th class="num">Store</th><th class="num">Var. CM*</th><th class="num">Net CM</th><th class="num">CM (Ref-Adj†)</th></tr>
    <tr><td><b>Day (06–24 IST)</b></td><td class="num">144,383</td><td class="num">575.30</td><td class="num">11.73</td><td class="num">15.00</td><td class="num">138.99</td><td class="num">34.81</td><td class="num">7.00</td><td class="num">0.00</td><td class="num">+97.17</td><td class="num"><b>+97.17</b></td><td class="num">+94.88 / +86.76</td></tr>
    <tr><td><b>Night Blended</b></td><td class="num">29,343</td><td class="num">475.08</td><td class="num">10.84</td><td class="num">11.58</td><td class="num">113.71</td><td class="num">58.00</td><td class="num">7.00</td><td class="num">70.23</td><td class="num">+48.71</td><td class="num" style="color:#DC2626"><b>−21.52</b></td><td class="num">−24.36 / −34.44</td></tr>
    <tr><td>Night — Control (₹25)</td><td class="num">13,589</td><td class="num">474.54</td><td class="num">10.81</td><td class="num">25.00</td><td class="num">126.99</td><td class="num">58.00</td><td class="num">7.00</td><td class="num">70.30</td><td class="num">+61.99</td><td class="num" style="color:#DC2626"><b>−8.31</b></td><td class="num">—</td></tr>
    <tr><td>Night — Free Deliv (₹0)</td><td class="num">15,754</td><td class="num">475.54</td><td class="num">10.87</td><td class="num">0.00</td><td class="num">102.26</td><td class="num">58.00</td><td class="num">7.00</td><td class="num">70.17</td><td class="num">+37.26</td><td class="num" style="color:#DC2626"><b>−32.91</b></td><td class="num">—</td></tr>
  </table>
  <p style="font-size:7pt;color:#475569;margin-top:-6px;">*Var. CM = contribution margin before fixed night store cost. †Ref-Adj shows two sensitivities: forfeiting 22% goods margin on refunded GMV / absorbing 100% of refunded GMV.</p>

  <div class="img-wrap"><img src="{img_b64('02_cm_by_hour_band.png')}" alt="CM by Hour"></div>
  <div class="img-wrap"><img src="{img_b64('03_city_economics_breakeven.png')}" alt="City Breakeven"></div>

  <p><b>Key insight on promos:</b> <code>NIGHT15</code> (5,317 orders, 18.1% of night orders) averages <b>₹59.82 discount</b> on a ₹472.33 basket, driving CM before store down from <b>₹51.21 → ₹37.41</b> (net CM <b>−₹32.91/order</b>). Gating <code>NIGHT15</code> to baskets ≥ ₹550 stops discounting already-small carts.</p>

  <div class="page-break"></div>

  <h2>M3 · The 12 Business Questions (Answer Table)</h2>
  <p>All answers are computed directly by DuckDB from <code>sql/02_business_questions.sql</code> (full SQL included in Appendix A below). Night = 00:00–03:59:59 IST; Since Launch = ≥ 2026-09-28 00:00:00 IST; cleaned, delivered orders only.</p>
  <table>
    <tr><th style="width:6%">#</th><th style="width:44%">Question</th><th style="width:50%">Answer</th></tr>
    {ans_rows_html}
  </table>

  <div class="page-break"></div>

  <h2>M4 · Free-Delivery Experiment Readout</h2>
  <p><b>Randomization &amp; Sanity Checks:</b> 42,000 users assigned <code>2026-09-28</code> (21,098 <code>free_delivery</code> vs. 20,902 <code>control</code>). <b>SRM check PASS</b> (χ² = {exp['srm_check']['chi2']:.3f}, p = {exp['srm_check']['p_value']:.3f}). <b>City balance PASS</b> (χ² = {exp['city_balance_chi2']['chi2']:.3f}, p = {exp['city_balance_chi2']['p_value']:.3f}). All 4 pre-launch covariate balance checks (W1–W8 orders, GMV, CM, and tenure) pass with p &gt; 0.25. Delivery-fee compliance is 100% (₹0 free vs ₹25 control at night; ₹15 both groups during day).</p>

  <div class="img-wrap"><img src="{img_b64('05_experiment_forest.png')}" alt="Experiment Forest Plot"></div>

  <table>
    <tr><th>Metric (Free Delivery vs. Control)</th><th class="num">Free Deliv</th><th class="num">Control</th><th class="num">Lift %</th><th class="num">95% CI (Diff)</th><th class="num">p-value</th></tr>
    {exp_table_rows}
  </table>
  <p style="font-size:7pt;color:#475569;margin-top:-6px;">Bootstrap 95% CI (2,000 resamples) on night orders/assigned user lift: <b>[{exp['bootstrap_night_order_lift_95_ci']['low_pct']:+.2f}%, {exp['bootstrap_night_order_lift_95_ci']['high_pct']:+.2f}%]</b>. Note: Night CM (incl. allocated store cost) shows a sign-flip % lift because Control is negative (−₹5.41/user vs −₹24.58/user).</p>

  <div class="img-wrap"><img src="{img_b64('04_experiment_novelty.png')}" alt="Novelty Decay"></div>
  <div class="callout-warn">
    <b>Novelty Decay Alert:</b> The free-delivery lift is <b>not sustainable</b>. Weekly regression reveals a statistically significant decay of <b>−4.26 percentage points/week (R² = 0.814, p = 0.0022)</b>. Average lift fell from <b>+22.56% (W9–W12)</b> to <b>+7.53% (W13–W16)</b>, reaching <b>−0.03% (p = 0.994) in Week 16</b>. Meanwhile, paying <code>control</code> volume grew +6.1% organically (1,659 → 1,761 orders/week).
  </div>

  <div class="page-break"></div>

  <h2>Bonus Analyses: Daytime Halo &amp; 4-Week Demand Forecast</h2>

  <h3>Bonus 1 · Do Night Users Order More During the Day?</h3>
  <p>To separate true spillover from selection bias, we tested (1) naive post-launch comparison, (2) pre-launch baseline difference, (3) <b>Difference-in-Differences (Post − Pre Δ day orders)</b>, (4) pre-controlled HC3 OLS, and (5) the <b>clean causal ITT</b> of free delivery on daytime orders. <b>Verdict: No daytime halo exists</b> — every test is statistically indistinguishable from zero.</p>
  <div class="img-wrap"><img src="{img_b64('07_bonus_halo_did.png')}" alt="Daytime Halo DiD"></div>

  <h3>Bonus 2 · 4-Week Night Demand Forecast (W17–W20: 23 Nov – 20 Dec 2026)</h3>
  <p>We fitted an additive <b>Holt-Winters Exponential Smoothing</b> model (level + trend + 7-day seasonality) across all 56 nights. On a 14-day holdout backtest (train first 42 nights), Holt-Winters achieved <b>MAPE = {fc['backtest_14d']['hw_mape_pct']:.2f}%</b> (RMSE = {fc['backtest_14d']['hw_rmse']:.1f} orders/day; seasonal naive baseline = {fc['backtest_14d']['seasonal_naive_mape_pct']:.2f}%). Daily linear trend is <b>{fc['linear_trend']['daily_slope_orders']:+.2f} orders/day (p &lt; 0.001)</b>, reflecting the free-delivery novelty fade.</p>
  <div class="img-wrap"><img src="{img_b64('08_bonus_forecast.png')}" alt="4-Week Night Forecast"></div>

  <table>
    <tr><th>Forecast Week</th><th>Date Range</th><th class="num">Forecast Night Orders</th><th class="num">Avg Orders / Store-Night (16 stores)</th><th class="num">95% Prediction Interval</th></tr>
    {fc_rows}
    <tr><td><b>4-Week Total</b></td><td><b>2026-11-23 to 2026-12-20</b></td><td class="num"><b>{fc['total_forecast_4wk_orders']:,.0f}</b></td><td class="num"><b>{fc['total_forecast_4wk_orders']/(16*28):.1f}</b></td><td class="num">vs. {fc['avg_recent_4wk_orders']:,.0f} prior 4 wks</td></tr>
  </table>

  <h2>M7 · AI Judgment: How AI Helped, How We Verified It &amp; One Place It Was Wrong</h2>
  <table>
    <tr><th style="width:32%">Where AI Accelerated Work</th><th style="width:34%">How We Verified Independently</th><th style="width:34%">Where AI / Auto-Inference Was Wrong</th></tr>
    <tr>
      <td>
        • Rapidly scaffolded DuckDB SQL ETL, statistical testing (SRM, Welch t-test, bootstrap CI, Holt-Winters forecast), Plotly/Streamlit dashboard with live read-only SQL chat, and HTML-to-PDF reports.<br>
        • Identified all five hidden data traps in minutes: cross-system dupes, UTC/IST mix, 13 city spellings, QA test rows, and the +6h refund timestamp lag.
      </td>
      <td>
        • Automated assertion comparing DuckDB UTC→IST output against pandas <code>tz_convert('Asia/Kolkata')</code> row-by-row on all 102,224 UTC rows.<br>
        • Exact conservation check: <code>SUM(night_store_cost_alloc) == 896 × ₹2,300 = ₹2,060,800.00</code>.<br>
        • Foreign-key city integrity check (0 mismatches vs stores, customers, riders).<br>
        • Cross-checked Q12 lift &amp; experiment CIs with both analytical Welch t-test and 2,000-resample bootstrap.
      </td>
      <td>
        <b>Real bug caught on first pipeline run:</b> In <code>sql/01_clean_and_model.sql</code>, the initial AI-authored ETL used <code>read_csv_auto()</code> without typing <code>created_at</code> as <code>VARCHAR</code>. On Windows (+05:30 IST), DuckDB silently parsed ISO-<code>Z</code> strings as host-local <code>TIMESTAMPTZ</code> — converting them to IST <i>before</i> our SQL explicitly added <code>+05:30</code> again! Every single <code>legacy_pos</code> row (<b>102,224 rows</b>) was double-shifted by <b>+11:00 instead of +05:30</b>. Our pandas cross-validation assertion immediately caught and failed the build, leading to the portable fix: <code>types={{'created_at': 'VARCHAR'}}</code>.<br><br>
        <i>Second analytical guardrail:</i> When verifying clean foreign-key cities, an initial pandas merge suffix bug compared raw dirty <code>city</code> instead of normalized <code>city_clean</code> — fixed immediately by checking the explicit DuckDB columns.
      </td>
    </tr>
  </table>

  <h2>M5 · Interactive Dashboard Overview</h2>
  <p>The accompanying Streamlit dashboard (<code>app/streamlit_app.py</code>) exposes all metrics (orders, GMV, net GMV, AOV, CM/order, repeat rate, on-time %, refund rate) filtered by <b>City, Hour Band, Week Range (W1–W16), Experiment Group, and Promo Code</b>. It includes 6 tabs: (1) Overview &amp; multi-dimensional drill-down, (2) Hourly Unit Economics + <b>live Night Restructuring What-If Simulator</b>, (3) Experiment Readout (M4), (4) Data Quality Audit (M1), (5) Daytime Halo &amp; 4-Week Forecast, and (6) <b>Bonus "Ask the Data" Chat</b> powered by live read-only DuckDB SQL.</p>

  <div class="page-break"></div>

  <h2>Appendix A · Standalone SQL Queries (Q1–Q12)</h2>
  <p style="font-size:8pt;color:#475569;">All queries below are executed verbatim from <code>sql/02_business_questions.sql</code> against <code>data_clean/zippto.duckdb</code>.</p>
  {sql_appendix_html}

  <div class="footer-note">
    Zippto Night Owl Case Study · All data, DuckDB SQL scripts, Jupyter notebook, Streamlit app, and PDF reports are fully reproducible via <code>python src/build_pipeline.py &amp;&amp; python src/analyze_all.py &amp;&amp; python src/generate_charts.py &amp;&amp; python src/build_reports.py</code>.
  </div>
</body>
</html>"""


def main() -> None:
    r = json.loads(RES_PATH.read_text(encoding="utf-8"))

    memo_html = OUT_DIR / "zippto_cfo_memo.html"
    memo_pdf = OUT_DIR / "zippto_cfo_memo.pdf"
    memo_html.write_text(build_cfo_memo(r), encoding="utf-8")
    render_pdf(memo_html, memo_pdf)

    rep_html = OUT_DIR / "zippto_full_report.html"
    rep_body_pdf = OUT_DIR / "_zippto_full_report_body.pdf"
    rep_pdf = OUT_DIR / "zippto_full_report.pdf"
    rep_html.write_text(build_full_report(r), encoding="utf-8")
    render_pdf(rep_html, rep_body_pdf)

    # Merge exact 1-page CFO memo PDF directly into full report as Page 2 (right after Cover)
    body_reader = PdfReader(str(rep_body_pdf))
    memo_reader = PdfReader(str(memo_pdf))
    writer = PdfWriter()
    writer.add_page(body_reader.pages[0])
    for mp in memo_reader.pages:
        writer.add_page(mp)
    for bp in body_reader.pages[1:]:
        writer.add_page(bp)
    with rep_pdf.open("wb") as f:
        writer.write(f)
    rep_body_pdf.unlink(missing_ok=True)
    print(f"[OK] Merged CFO memo into full report: {rep_pdf} ({len(writer.pages)} pages, {rep_pdf.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
