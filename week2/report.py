"""Render the saved results as a self-contained, offline HTML comparison."""

import argparse, json
from html import escape
from pathlib import Path
import pandas as pd

STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f4f7f8;color:#123141;font:16px/1.45 system-ui,sans-serif}
main{width:min(960px,96%);margin:auto;padding:25px 8px}
header{background:#112e3d;color:white;padding:26px;border-radius:14px}
header p{color:#d4e9f2}.label{letter-spacing:2px;font-size:12px;font-weight:750;color:#8ee6cb}
h1{font-size:clamp(24px,4vw,38px);line-height:1.15;margin:.4em 0}
h2{font-size:21px;line-height:1.1;margin:0 0 14px}p{margin:8px 0}
article{border-radius:12px;background:white;padding:20px;border:1px solid #dbe3e8;margin:14px 0;break-inside:avoid}
table{border-collapse:collapse;width:100%;font-size:14px;font-variant-numeric:tabular-nums}
th,td{text-align:right;padding:9px;border-bottom:1px solid #dde7ea;white-space:nowrap}
th:first-child,td:first-child{text-align:left}th{color:#435d69;font-size:13px}
.low{font-weight:700;background:#d9f6ed;color:#075744}.pane{overflow:auto}
.track{background:#e4ebef;height:15px;border-radius:3px;overflow:hidden}.track div{height:100%;background:#698299}
.track div.win{background:#05785e}.bar{display:grid;grid-template-columns:118px 1fr 72px;align-items:center;gap:10px;margin:12px 0;font-size:14px}
.bar strong{text-align:right;font-variant-numeric:tabular-nums}
small,footer{display:block;font-size:13px;color:#425f6b;margin-top:12px}
summary{font-weight:700;cursor:pointer}a{color:#006e5a}
@media(max-width:550px){article,header{padding:14px}.bar{grid-template-columns:99px 1fr 63px;gap:4px;font-size:13px}}
"""


def grid(headers, rows):
    return (
        '<div class="pane"><table><thead><tr>'
        + "".join(f"<th>{escape(x)}</th>" for x in headers)
        + "</tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table></div>"
    )


def render(d):
    info = json.loads((d / "selection.json").read_text())
    b = pd.read_csv(d / "leaderboard.csv").set_index("model")
    top = b.sort_values(["wape_pct", "rmse"])
    winner = top.index[0]
    gap = top.wape_pct.iloc[1] - top.wape_pct.iloc[0]
    fields = ["mae", "rmse", "wape_pct", "bias"]
    fragments = [
        f"""<!DOCTYPE html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SupplyMind AI | Week 2 results</title><style>{STYLE}</style>
<main><header><div class="label">SUPPLYMIND AI &nbsp; / &nbsp; WEEK 02</div>
<h1>{escape(winner)} leads on validation WAPE</h1>
<p>{int(b.n.iloc[0]):,} forecasts per model across three weeks and {info['pairs']} store-product pairs. The lead over {escape(top.index[1])} is {gap:.3f} percentage points.</p></header>
<article><h2>Pooled absolute error</h2>"""
    ]
    largest = b.wape_pct.max()
    for m, r in b.iterrows():
        cls = "win" if m == winner else ""
        pct = 100 * r.wape_pct / max(largest, 0.001)
        fragments.append(
            f'<div class="bar"><span>{escape(m)}</span><div class="track"><div class="{cls}" style="width:{pct:.4f}%"></div></div><strong>{r.wape_pct:.2f}%</strong></div>'
        )
    rows = []
    for m, r in b.iterrows():
        row = "<tr><td>" + escape(m) + "</td>"
        for col in fields:
            cls = "low" if abs(r[col]) == b[col].abs().min() else ""
            row += f'<td class="{cls}">{r[col]:.4f}</td>'
        rows.append(row + "</tr>")
    fragments.append(grid(["Model", "MAE", "RMSE", "WAPE (%)", "Bias"], rows))
    fragments.append(
        "<small>Lower errors are better. Bias is forecast minus actual, so values closer to zero are better. All metrics except WAPE use normalised sales. Bars start at zero and end at the highest WAPE.</small></article>"
    )
    for kind, heading, note in [
        (
            "fold",
            "By forecast week",
            "Each model was fitted from scratch before each validation week.",
        ),
        (
            "h",
            "By lead time",
            "Every forecast in a given week used the same cutoff. Look for horizons where the simple baseline wins.",
        ),
        (
            "availability",
            "By recorded availability",
            "The reporting window is 06:00 to 22:00. Future stock status was used only to group errors after forecasting.",
        ),
    ]:
        frame = pd.read_csv(d / f"by_{kind}.csv")
        preds = pd.read_csv(d / "predictions.csv")
        rows = []
        for k, group in frame.groupby(kind):
            v = group.set_index("model")
            key = str(k)
            if kind == "fold":
                dates = preds[preds.fold == k].target
                key = dates.min()[5:] + " to " + dates.max()[5:]
            elif kind == "h":
                key = f"Day {k}"
            rows.append(
                f"<tr><td>{escape(key)}</td><td>{int(v.n.iloc[0])}</td>"
                + "".join(
                    '<td class="{}">{:.2f}%</td>'.format(
                        "low" if v.loc[m, "wape_pct"] == v.wape_pct.min() else "",
                        v.loc[m, "wape_pct"],
                    )
                    for m in b.index
                )
                + "</tr>"
            )
        fragments.append(
            f"<article><h2>{heading}</h2>"
            + grid(["Group", "Rows"] + list(b.index), rows)
            + f"<small>WAPE by model. {note}</small></article>"
        )
    fragments.append(
        """<article><details><summary>How to interpret this run</summary><p>WAPE is the sum of absolute errors divided by the sum of actual sales, expressed as a percentage. It measures error, not classification accuracy. A near tie over three weeks is weak evidence for preferring one tree model long term.</p><p>These forecasts target observed sales. Customers unable to purchase during stockouts are not represented in sales totals. The official evaluation week remains unscored.</p></details></article>
<footer>Sample and derived forecasts from <a href="https://huggingface.co/datasets/Dingdong-Inc/FreshRetailNet-50K">Dingdong-Inc, FreshRetailNet-50K</a> under <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Windows shown as month-day in 2024.</footer></main></html>"""
    )
    (d / "report.html").write_text("".join(fragments), encoding="utf8")
    print("Open", d / "report.html")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "folder",
        type=Path,
        nargs="?",
        default=Path(__file__).resolve().parents[1] / "ml/runs/week2-01",
    )
    render(parser.parse_args().folder)
