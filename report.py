import sqlite3
import json
import webbrowser
import os
from datetime import date

DB = "budget.db"
OUT = "report.html"

# Categorical palette (from the data-viz palette, validated). First 7 hues get
# their own color; everything past the top 7 folds into a neutral "Other".
COLORS_LIGHT = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100",
                "#e87ba4", "#008300", "#4a3aa7"]
COLORS_DARK  = ["#3987e5", "#d95926", "#199e70", "#c98500",
                "#d55181", "#008300", "#9085e9"]
OTHER_COLOR = "#898781"
MAX_SLICES = 7


def prettify(cat):
    if not cat:
        return "Uncategorized"
    return cat.replace("_", " ").title()


def get_month_spending(month_prefix):
    """Return [(category, total), ...] for this month, spending only, high->low."""
    conn = sqlite3.connect(DB)
    cur = conn.cursor()
    cur.execute(
        """
        SELECT category, SUM(amount) AS total
        FROM transactions
        WHERE date LIKE ? AND amount > 0
        GROUP BY category
        ORDER BY total DESC
        """,
        (month_prefix + "%",),
    )
    rows = cur.fetchall()
    conn.close()
    return rows


def fold_to_other(rows):
    """Keep the top MAX_SLICES categories; combine the rest into 'Other'."""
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
    return labels, values, colors_light, colors_dark


def build_html(month_label, labels, values, colors_light, colors_dark):
    total = round(sum(values), 2)
    data = {
        "labels": labels,
        "values": values,
        "colorsLight": colors_light,
        "colorsDark": colors_dark,
    }
    # Table rows (the "relief"/table view so identity isn't color-only)
    table_rows = "".join(
        f'<tr><td><span class="swatch" style="--c-light:{cl};--c-dark:{cd}"></span>{lab}</td>'
        f'<td class="num">${val:,.2f}</td>'
        f'<td class="num">{(val / total * 100 if total else 0):.1f}%</td></tr>'
        for lab, val, cl, cd in zip(labels, values, colors_light, colors_dark)
    )

    empty_card = "<div class='card'><p class='empty'>No spending recorded this month yet.</p></div>"
    full_card = f'''
    <div class="card">
      <div class="chart-box"><canvas id="donut"></canvas></div>
      <table>
        <thead><tr><th>Category</th><th class="num">Amount</th><th class="num">Share</th></tr></thead>
        <tbody>{table_rows}</tbody>
      </table>
    </div>'''
    body_card = empty_card if not values else full_card

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Spending — {month_label}</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4"></script>
<style>
  :root {{
    --surface: #fcfcfb; --plane: #f9f9f7;
    --ink: #0b0b0b; --ink2: #52514e; --muted: #898781;
    --grid: #e1e0d9; --border: rgba(11,11,11,.10);
  }}
  @media (prefers-color-scheme: dark) {{
    :root {{
      --surface: #1a1a19; --plane: #0d0d0d;
      --ink: #ffffff; --ink2: #c3c2b7; --muted: #898781;
      --grid: #2c2c2a; --border: rgba(255,255,255,.10);
    }}
    .swatch {{ background: var(--c-dark); }}
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 32px 20px; background: var(--plane); color: var(--ink);
    font-family: system-ui, -apple-system, "Segoe UI", sans-serif;
  }}
  .wrap {{ max-width: 860px; margin: 0 auto; }}
  h1 {{ font-size: 15px; font-weight: 600; color: var(--ink2); margin: 0 0 4px;
        text-transform: uppercase; letter-spacing: .04em; }}
  .total {{ font-size: 44px; font-weight: 700; margin: 0 0 28px; }}
  .card {{
    background: var(--surface); border: 1px solid var(--border);
    border-radius: 14px; padding: 24px; display: flex; gap: 32px;
    align-items: center; flex-wrap: wrap;
  }}
  .chart-box {{ flex: 0 0 260px; max-width: 100%; }}
  table {{ flex: 1 1 320px; border-collapse: collapse; min-width: 280px; }}
  th, td {{ text-align: left; padding: 9px 8px; font-size: 14px;
           border-bottom: 1px solid var(--grid); }}
  th {{ color: var(--muted); font-weight: 500; font-size: 12px;
        text-transform: uppercase; letter-spacing: .03em; }}
  td.num, th.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
  tr:last-child td {{ border-bottom: none; }}
  .swatch {{ display: inline-block; width: 10px; height: 10px; border-radius: 3px;
             margin-right: 9px; background: var(--c-light); vertical-align: middle; }}
  .empty {{ color: var(--ink2); font-size: 15px; }}
</style>
</head>
<body>
  <div class="wrap">
    <h1>Spending &middot; {month_label}</h1>
    <p class="total">${total:,.2f}</p>
    {body_card}
  </div>
<script>
  const DATA = {json.dumps(data)};
  if (DATA.values.length) {{
    const dark = matchMedia("(prefers-color-scheme: dark)").matches;
    const surface = dark ? "#1a1a19" : "#fcfcfb";
    const colors = dark ? DATA.colorsDark : DATA.colorsLight;
    new Chart(document.getElementById("donut"), {{
      type: "doughnut",
      data: {{
        labels: DATA.labels,
        datasets: [{{
          data: DATA.values,
          backgroundColor: colors,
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
</script>
</body>
</html>"""


def main():
    month_prefix = date.today().strftime("%Y-%m-")     # e.g. "2026-07-"
    month_label = date.today().strftime("%B %Y")        # e.g. "July 2026"
    rows = get_month_spending(month_prefix)
    labels, values, colors_light, colors_dark = fold_to_other(rows)
    html = build_html(month_label, labels, values, colors_light, colors_dark)
    with open(OUT, "w") as f:
        f.write(html)
    webbrowser.open("file://" + os.path.abspath(OUT))
    print(f"Wrote {OUT} — {len(rows)} categories, ${sum(values):,.2f} total.")


if __name__ == "__main__":
    main()