import sqlite3
import json
import webbrowser
import os
from datetime import date

from config import DB_PATH, REPORT_PATH, MONTHLY_BUDGET

DB = DB_PATH
OUT = REPORT_PATH

# Categorical palette (from the data-viz palette, validated). First 7 hues get
# their own color; everything past the top 7 folds into a neutral "Other".
COLORS_LIGHT = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100",
                "#e87ba4", "#008300", "#4a3aa7"]
COLORS_DARK  = ["#3987e5", "#d95926", "#199e70", "#c98500",
                "#d55181", "#008300", "#9085e9"]
OTHER_COLOR = "#898781"
MAX_SLICES = 7

# Status palette (fixed, never themed). Paired with a glyph + label everywhere
# it appears, so the color never carries the meaning on its own.
STATUS = {
    "good":     ("#0ca30c", "✓", "Left to spend"),
    "warning":  ("#fab219", "!", "Left — close to limit"),
    "serious":  ("#ec835a", "!", "Left — nearly at limit"),
    "critical": ("#d03b3b", "×", "Over budget"),
}

TOP_VENDORS = 5

def render_report():
    month_prefix = date.today().strftime("%Y-%m-")     # e.g. "2026-07-"
    month_label = date.today().strftime("%B %Y")        # e.g. "July 2026"
    return build_html(month_label, *collect(month_prefix))


def collect(month_prefix):
    """Everything the four quadrants need, in render order."""
    spending = fold_to_other(get_month_spending(month_prefix))
    income = fold_to_other(get_month_income(month_prefix))
    vendors = get_top_vendors(month_prefix)
    budget = budget_status(spending["total"])
    return spending, income, vendors, budget


def prettify(cat):
    if not cat:
        return "Uncategorized"
    return cat.replace("_", " ").title()


def get_month_spending(month_prefix):
    # Returns the spending for the current month, by category.
    # Plaid convention: a positive amount is money leaving the account.
    return _grouped_totals(
        """
        SELECT category, SUM(amount) AS total
        FROM transactions
        WHERE date LIKE ? AND amount > 0
        GROUP BY category
        ORDER BY total DESC
        """,
        month_prefix,
    )


def get_month_income(month_prefix):
    # Returns total income of the current month
    return _grouped_totals(
        """
        SELECT category, SUM(-amount) AS total
        FROM transactions
        WHERE date LIKE ? AND amount < 0
        GROUP BY category
        ORDER BY total DESC
        """,
        month_prefix,
    )


def get_top_vendors(month_prefix, limit=TOP_VENDORS):
    # Returns the merchants the most money went to this month
    return _grouped_totals(
        """
        SELECT name, SUM(amount) AS total
        FROM transactions
        WHERE date LIKE ? AND amount > 0
        GROUP BY name
        ORDER BY total DESC
        LIMIT ?
        """,
        month_prefix,
        limit,
    )


def _grouped_totals(sql, month_prefix, *extra_params):
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    cur.execute(sql, (month_prefix + "%",) + extra_params)
    rows = cur.fetchall()
    conn.close()
    return rows

def budget_status(spent):
    budget = MONTHLY_BUDGET
    pct = (spent / budget * 100) if budget else 0
    if pct > 100:
        key = "critical"
    elif pct > 90:
        key = "serious"
    elif pct > 75:
        key = "warning"
    else:
        key = "good"
    color, glyph, label = STATUS[key]
    return {
        "spent": round(spent, 2),
        "budget": round(budget, 2),
        "pct": pct,
        "remaining": round(budget - spent, 2),
        "color": color,
        "glyph": glyph,
        "label": label,
    }


def fold_to_other(rows):
    top = rows[:MAX_SLICES]
    rest = rows[MAX_SLICES:]
    labels = [prettify(c) for c, _ in top]
    values = [round(t, 2) for _, t in top]
    colors_light = COLORS_LIGHT[: len(top)]
    colors_dark = COLORS_DARK[: len(top)]
    if rest:
        labels.append("Other")
        values.append(round(sum(t for _, t in rest), 2))
        colors_light.append(OTHER_COLOR)
        colors_dark.append(OTHER_COLOR)
    return {
        "labels": labels,
        "values": values,
        "colorsLight": colors_light,
        "colorsDark": colors_dark,
        "total": round(sum(values), 2),
    }


def donut_card(title, data, canvas_id, empty_msg):
    if not data["values"]:
        return f"""
      <section class="card">
        <h2>{title}</h2>
        <p class="empty">{empty_msg}</p>
      </section>"""

    total = data["total"]
    rows = "".join(
        f'<tr><td><span class="swatch" style="--c-light:{cl};--c-dark:{cd}"></span>{lab}</td>'
        f'<td class="num">${val:,.2f}</td>'
        f'<td class="num">{(val / total * 100 if total else 0):.1f}%</td></tr>'
        for lab, val, cl, cd in zip(
            data["labels"], data["values"], data["colorsLight"], data["colorsDark"]
        )
    )
    return f"""
      <section class="card">
        <h2>{title}</h2>
        <p class="figure">${total:,.2f}</p>
        <div class="chart-box"><canvas id="{canvas_id}"></canvas></div>
        <table>
          <thead><tr><th>Category</th><th class="num">Amount</th><th class="num">Share</th></tr></thead>
          <tbody>{rows}</tbody>
        </table>
      </section>"""


def vendors_card(vendors):
    """Top merchants as a horizontal bar list — one series, one color."""
    if not vendors:
        return """
      <section class="card">
        <h2>Top Merchants</h2>
        <p class="empty">No merchants recorded this month yet.</p>
      </section>"""

    top = max(t for _, t in vendors)
    bars = "".join(
        f'<li><div class="bar-head"><span class="bar-name">{name}</span>'
        f'<span class="bar-val">${total:,.2f}</span></div>'
        f'<div class="bar-track"><div class="bar-fill" style="width:{(total / top * 100):.1f}%"></div></div></li>'
        for name, total in vendors
    )
    return f"""
      <section class="card">
        <h2>Top {len(vendors)} Merchants</h2>
        <ol class="bars">{bars}</ol>
      </section>"""


def budget_card(b):
    """Spending against the monthly target: status glyph + label + progress bar."""
    fill = min(b["pct"], 100)
    return f"""
      <section class="card">
        <h2>Monthly Budget</h2>
        <p class="figure">${abs(b["remaining"]):,.2f}</p>
        <p class="status" style="--status:{b["color"]}">
          <span class="status-glyph" aria-hidden="true">{b["glyph"]}</span>{b["label"]}
        </p>
        <div class="budget-track">
          <div class="budget-fill" style="width:{fill:.1f}%;--status:{b['color']}"></div>
        </div>
        <table>
          <tbody>
            <tr><td>Spent</td><td class="num">${b["spent"]:,.2f}</td></tr>
            <tr><td>Budget</td><td class="num">${b["budget"]:,.2f}</td></tr>
          </tbody>
        </table>
        <p class="note">{b["pct"]:.0f}% of budget used</p>
      </section>"""


def build_html(month_label, spending, income, vendors, budget):
    charts = {"spend": spending, "income": income}

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Budget — {month_label}</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4"></script>
<style>
  :root {{
    --surface: #fcfcfb; --plane: #f9f9f7;
    --ink: #0b0b0b; --ink2: #52514e; --muted: #898781;
    --grid: #e1e0d9; --border: rgba(11,11,11,.10);
    --track: #e1e0d9; --series1: #2a78d6;
  }}
  @media (prefers-color-scheme: dark) {{
    :root {{
      --surface: #1a1a19; --plane: #0d0d0d;
      --ink: #ffffff; --ink2: #c3c2b7; --muted: #898781;
      --grid: #2c2c2a; --border: rgba(255,255,255,.10);
      --track: #2c2c2a; --series1: #3987e5;
    }}
    .swatch {{ background: var(--c-dark); }}
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 32px 20px; background: var(--plane); color: var(--ink);
    font-family: system-ui, -apple-system, "Segoe UI", sans-serif;
  }}
  .wrap {{ max-width: 1080px; margin: 0 auto; }}
  h1 {{ font-size: 15px; font-weight: 600; color: var(--ink2); margin: 0 0 24px;
        text-transform: uppercase; letter-spacing: .04em; }}
  h2 {{ font-size: 12px; font-weight: 500; color: var(--muted); margin: 0 0 6px;
        text-transform: uppercase; letter-spacing: .03em; }}
  .grid {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 20px; }}
  @media (max-width: 760px) {{ .grid {{ grid-template-columns: minmax(0, 1fr); }} }}
  .card {{
    background: var(--surface); border: 1px solid var(--border);
    border-radius: 14px; padding: 22px; min-width: 0;
  }}
  .figure {{ font-size: 36px; font-weight: 700; margin: 0 0 18px; }}
  .chart-box {{ width: 180px; max-width: 100%; margin: 0 auto 18px; }}
  table {{ width: 100%; border-collapse: collapse; }}
  th, td {{ text-align: left; padding: 8px 6px; font-size: 13px;
           border-bottom: 1px solid var(--grid); }}
  th {{ color: var(--muted); font-weight: 500; font-size: 11px;
        text-transform: uppercase; letter-spacing: .03em; }}
  td.num, th.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
  tr:last-child td {{ border-bottom: none; }}
  .swatch {{ display: inline-block; width: 10px; height: 10px; border-radius: 3px;
             margin-right: 9px; background: var(--c-light); vertical-align: middle; }}
  .empty {{ color: var(--ink2); font-size: 14px; margin: 12px 0 0; }}
  .note {{ color: var(--muted); font-size: 12px; margin: 14px 0 0; }}

  /* Top-merchant bars — one series, one color, 4px rounded data-end */
  .bars {{ list-style: none; margin: 0; padding: 0; }}
  .bars li {{ margin-bottom: 16px; }}
  .bars li:last-child {{ margin-bottom: 0; }}
  .bar-head {{ display: flex; justify-content: space-between; gap: 12px;
               font-size: 13px; margin-bottom: 6px; }}
  .bar-name {{ overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
  .bar-val {{ color: var(--ink2); font-variant-numeric: tabular-nums; flex: none; }}
  .bar-track {{ background: var(--track); border-radius: 4px; height: 8px; }}
  .bar-fill {{ background: var(--series1); border-radius: 4px; height: 100%;
               min-width: 4px; }}

  /* Budget progress — status color always paired with the glyph + label */
  .status {{ font-size: 13px; font-weight: 600; color: var(--status);
             margin: 0 0 14px; display: flex; align-items: center; gap: 7px; }}
  .status-glyph {{
    display: inline-flex; align-items: center; justify-content: center;
    width: 17px; height: 17px; border-radius: 50%; flex: none;
    background: var(--status); color: var(--surface); font-size: 11px; font-weight: 700;
  }}
  .budget-track {{ background: var(--track); border-radius: 4px; height: 10px;
                   margin-bottom: 20px; }}
  .budget-fill {{ background: var(--status); border-radius: 4px; height: 100%;
                  min-width: 4px; }}
</style>
</head>
<body>
  <div class="wrap">
    <h1>Budget &middot; {month_label}</h1>
    <div class="grid">
{donut_card("Spending", spending, "spendChart", "No spending recorded this month yet.")}
{donut_card("Income", income, "incomeChart", "No income recorded this month yet.")}
{vendors_card(vendors)}
{budget_card(budget)}
    </div>
  </div>
<script>
  const CHARTS = {json.dumps(charts)};
  const dark = matchMedia("(prefers-color-scheme: dark)").matches;
  const surface = dark ? "#1a1a19" : "#fcfcfb";

  function drawDonut(canvasId, data) {{
    const el = document.getElementById(canvasId);
    if (!el || !data.values.length) return;
    new Chart(el, {{
      type: "doughnut",
      data: {{
        labels: data.labels,
        datasets: [{{
          data: data.values,
          backgroundColor: dark ? data.colorsDark : data.colorsLight,
          borderColor: surface,   // 2px surface gap between slices
          borderWidth: 2,
        }}],
      }},
      options: {{
        cutout: "62%",
        plugins: {{
          legend: {{ display: false }},
          tooltip: {{
            callbacks: {{
              label: (c) => " " + c.label + ": $" + c.parsed.toLocaleString(
                undefined, {{minimumFractionDigits: 2, maximumFractionDigits: 2}}),
            }},
          }},
        }},
      }},
    }});
  }}

  drawDonut("spendChart", CHARTS.spend);
  drawDonut("incomeChart", CHARTS.income);
</script>
</body>
</html>"""


def main():
    month_prefix = date.today().strftime("%Y-%m-")     # e.g. "2026-07-"
    month_label = date.today().strftime("%B %Y")        # e.g. "July 2026"
    spending, income, vendors, budget = collect(month_prefix)
    html = build_html(month_label, spending, income, vendors, budget)
    with open(OUT, "w") as f:
        f.write(html)
    webbrowser.open("file://" + os.path.abspath(OUT))
    print(
        f"Wrote {OUT} — spending ${spending['total']:,.2f}, "
        f"income ${income['total']:,.2f}, {len(vendors)} merchants, "
        f"{budget['pct']:.0f}% of budget."
    )


if __name__ == "__main__":
    main()
