"""Generate a clean, well-structured Jupyter notebook in notebooks/zippto_analysis.ipynb."""
from __future__ import annotations

from pathlib import Path
import nbformat as nbf

ROOT = Path(__file__).resolve().parents[1]
NB_DIR = ROOT / "notebooks"


def main() -> None:
    NB_DIR.mkdir(parents=True, exist_ok=True)
    nb = nbf.v4.new_notebook()
    nb.metadata = {
        "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
        "language_info": {"name": "python", "version": "3.11"},
    }

    cells = [
        nbf.v4.new_markdown_cell(
            "# Zippto Night Owl — End-to-End Analytics Notebook\n\n"
            "Reproducible walkthrough covering **M1 Data Quality**, **M2 Unit Economics**, "
            "**M3 Q1–Q12 SQL Queries**, **M4 Free-Delivery Experiment Readout**, "
            "**Bonus Daytime Halo**, and **Bonus 4-Week Night Demand Forecast**.\n\n"
            "> **Note:** Run `python src/build_pipeline.py` and `python src/analyze_all.py` first "
            "to populate `data_clean/zippto.duckdb` and `outputs/results.json`."
        ),
        nbf.v4.new_code_cell(
            "import json\n"
            "from pathlib import Path\n"
            "import duckdb\n"
            "import pandas as pd\n"
            "import numpy as np\n"
            "from IPython.display import display, Markdown\n\n"
            "ROOT = Path('..').resolve() if Path.cwd().name == 'notebooks' else Path('.').resolve()\n"
            "con = duckdb.connect(str(ROOT / 'data_clean' / 'zippto.duckdb'), read_only=True)\n"
            "results = json.loads((ROOT / 'outputs' / 'results.json').read_text(encoding='utf-8'))\n"
            "print('Loaded DuckDB tables:', con.execute('SHOW TABLES').df()['name'].tolist())"
        ),
        nbf.v4.new_markdown_cell("## 1. M1 Data Quality Audit & Cleaning Funnel"),
        nbf.v4.new_code_cell(
            "m1 = results['m1_audit']\n"
            "funnel = pd.DataFrame([\n"
            "    ('Raw orders.csv', m1['raw_rows'], 0),\n"
            "    ('After dedup (order_id, status)', m1['after_dedup_rows'], -m1['total_duplicates_removed']),\n"
            "    ('After removing QA test orders', m1['after_test_removal_rows'], -m1['test_rows_unique_removed']),\n"
            "    ('Delivered orders (fact table)', 316981, -(m1['after_test_removal_rows'] - 316981)),\n"
            "], columns=['Stage', 'Rows', 'Delta'])\n"
            "display(funnel)\n"
            "print('Refund trap (+6h lag):', m1['refund_trap'])\n"
            "print('UTC rows raw:', m1['utc_rows_raw'], '| Shifted to night:', m1['utc_shifted_into_night_delivered'])"
        ),
        nbf.v4.new_markdown_cell("## 2. M3 — All 12 Business Questions (Exact SQL Executed Live)"),
        nbf.v4.new_code_cell(
            "for qid, payload in results['questions'].items():\n"
            "    display(Markdown(f'### {qid}'))\n"
            "    display(con.execute(payload['sql']).df())"
        ),
        nbf.v4.new_markdown_cell("## 3. M2 — Unit Economics by Day/Night, Experiment Group & City"),
        nbf.v4.new_code_cell(
            "display(Markdown('### Day vs. Night Unit Economics'))\n"
            "display(pd.DataFrame(results['unit_economics']['day_vs_night'])[['day_night','orders','gmv_per_order','discount_per_order','delivery_fee_per_order','net_rev_per_order','rider_cost_per_order','packaging_cost_per_order','store_cost_per_order','cm_before_store_per_order','cm_per_order','contribution_margin']])\n\n"
            "display(Markdown('### Night Orders by Experiment Group'))\n"
            "display(pd.DataFrame(results['unit_economics']['night_by_experiment_group'])[['experiment_group','orders','aov','avg_delivery_fee','net_rev_per_order','store_cost_per_order','cm_before_store_per_order','cm_per_order','total_cm']])\n\n"
            "display(Markdown('### City Breakeven Analysis (4 Night Stores × 56 Nights/City)'))\n"
            "display(pd.DataFrame(results['unit_economics']['breakeven_by_city']))"
        ),
        nbf.v4.new_markdown_cell("## 4. M4 — Free-Delivery Experiment Readout & Novelty Decay"),
        nbf.v4.new_code_cell(
            "exp = results['experiment']\n"
            "print('SRM check:', exp['srm_check'])\n"
            "print('City balance check:', exp['city_balance_chi2'])\n"
            "print('Bootstrap 95% CI on orders/user lift:', exp['bootstrap_night_order_lift_95_ci'])\n"
            "display(Markdown('### ITT Metrics'))\n"
            "display(pd.DataFrame(exp['itt_metrics']))\n"
            "display(Markdown('### Week-by-Week Novelty Decay (W9–W16)'))\n"
            "display(pd.DataFrame(exp['novelty_effect']['weekly']))"
        ),
        nbf.v4.new_markdown_cell("## 5. Bonus — Daytime Halo Check & 4-Week Night Demand Forecast"),
        nbf.v4.new_code_cell(
            "halo = results['bonus_daytime_halo']\n"
            "display(Markdown('### Daytime Halo by Night Usage Tier'))\n"
            "display(pd.DataFrame(halo['by_night_tier']))\n"
            "print('DiD day orders:', halo['did_day_orders'])\n"
            "print('Causal ITT day orders:', halo['causal_itt_day_orders'])\n\n"
            "fc = results['bonus_forecast']\n"
            "display(Markdown(f\"### 4-Week Holt-Winters Forecast (14d Backtest MAPE = {fc['backtest_14d']['hw_mape_pct']:.2f}%)\"))\n"
            "display(pd.DataFrame(fc['forecast_weekly']))"
        ),
        nbf.v4.new_markdown_cell("## 6. Close Connection"),
        nbf.v4.new_code_cell("con.close()\nprint('Done.')"),
    ]
    nb.cells = cells
    out_nb = NB_DIR / "zippto_analysis.ipynb"
    nbf.write(nb, out_nb)
    print(f"[OK] Wrote {out_nb}")


if __name__ == "__main__":
    main()
