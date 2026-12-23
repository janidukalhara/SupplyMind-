"""Write a self-contained, training-only HTML report without a notebook server."""

from pathlib import Path
import pandas as pd
import argparse, html

ROOT = Path(__file__).resolve().parent


def bars(series, caption, colour, pct=False):
    limit = 1 if pct else max(series.max() * 1.02, 0.01)
    chart = []
    for name, value in series.items():
        text = f"{value:.1%}" if pct else f"{value:.3f}"
        chart.append(
            f'<div class="row"><span>{name}</span><div class="track"><div style="width:{100*value/limit:.2f}%;background:{colour}"></div></div><b>{text}</b></div>'
        )
    return f"<section><h3>{caption}</h3>" + "".join(chart) + "</section>"


def chart(frame):
    s = frame.sale_amount.to_numpy()
    maximum = max(max(s), 0.1)
    legend = (
        f"Store {int(frame.store_id.iloc[0])} / product {int(frame.product_id.iloc[0])}"
    )
    points = []
    marks = []
    shades = []
    for i, row in enumerate(frame.itertuples()):
        x, y = 8 + i * 11, 121 - 110 * row.sale_amount / maximum
        points.append(f"{x:.1f},{y:.1f}")
        if row.stock_hour6_22_cnt:
            shades.append(
                f'<rect x="{x-5}" y="6" width="10" height="115" fill="#fbe7c6"/>'
            )
        label = f"{row.dt.date()} | sales {row.sale_amount:.3f} | {row.stock_hour6_22_cnt} stockout hours"
        marks.append(
            f'<circle cx="{x}" cy="{y:.1f}" r="3" fill="#136b61"><title>{html.escape(label)}</title></circle>'
        )
    return f'<article><h3>{legend}</h3><p>Peak {maximum:.2f} &nbsp; / &nbsp; {int(frame.had_stockout_06_22.sum())} days with stockouts</p><svg viewBox="0 0 765 132" aria-label="Daily normalised sales"><title>{legend}</title>{"".join(shades)}<path d="M8 121H756" stroke="#adbec5"/><polyline points="{" ".join(points)}" fill="none" stroke="#136b61" stroke-width="2"/>{"".join(marks)}</svg><footer><span>{frame.dt.min().date()}</span><span>{frame.dt.max().date()}</span></footer></article>'


def report(path):
    x = pd.read_parquet(path / "daily.parquet")
    hist = x[x.dt < x.dt.min() + pd.Timedelta(days=69)]
    byday = hist.groupby(hist.dt.dt.weekday)[
        ["sale_amount", "had_stockout_06_22"]
    ].mean()
    byday.index = "Mon Tue Wed Thu Fri Sat Sun".split()
    keys = ["store_id", "product_id"]
    rank = hist.groupby(keys).sale_amount.mean().sort_values()
    group = hist.groupby(keys)
    cards = "".join(
        chart(group.get_group(k))
        for k in dict.fromkeys(
            [rank.index[0], rank.index[len(rank) // 2], rank.index[-1]]
        )
    )
    body = f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SupplyMind AI | First training window</title><style>
body{{font:16px/1.5 system-ui,sans-serif;margin:0;background:#f0f6f6;color:#133043}}
main{{max-width:940px;margin:auto;padding:32px 18px}}h1{{font-size:clamp(28px,5vw,46px);letter-spacing:-.04em;line-height:1.1;margin:12px 0}}h2{{margin:28px 0 8px}}h3,p{{margin:0 0 12px}}.eyebrow,a{{color:#116659}}.eyebrow{{font-weight:700;letter-spacing:2px;font-size:13px}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(340px,100%),1fr));gap:14px;margin-top:22px}}
section,article{{background:white;padding:20px;border:1px solid #d7e5e6;border-radius:14px}}article{{margin-bottom:14px}}.row{{display:grid;grid-template-columns:42px 1fr 54px;align-items:center;margin:8px 0;gap:8px;font-size:14px;font-variant-numeric:tabular-nums}}b{{text-align:right}}.track,.track div{{height:13px;border-radius:3px;background:#eff4f4}}svg{{width:100%;display:block}}footer{{display:flex;justify-content:space-between;font-size:13px;color:#426173}}mark{{background:#fbe7c6}}small{{display:block;margin:18px 0}}
</style><main><div class="eyebrow">SUPPLYMIND AI &nbsp; / &nbsp; WEEK 01</div><h1>When did the shelf run empty?</h1>
<p>First 69 days only · {len(hist):,} observations · {len(rank)} store-product pairs · {hist.dt.min().date()} to {hist.dt.max().date()}</p>
<p>The source scales sales to normalised values. A stockout day has at least one unavailable hour between 06:00 and 22:00. Sales show what was purchased. Unmet demand remains unknown.</p>
<div class="grid">{bars(byday.sale_amount,"Mean normalised sales","#157867")}{bars(byday.had_stockout_06_22,"Share of rows with a stockout","#bf771d",True)}</div>
<h2>Examples by sales volume</h2><p>Low, median-ranked and high volumes use independent vertical scales starting at zero. <mark>Amber shading</mark> marks stockout days. Hover over a point to inspect the day.</p>{cards}
<small>Derived from <a href="https://huggingface.co/datasets/Dingdong-Inc/FreshRetailNet-50K">Dingdong-Inc, FreshRetailNet-50K</a> · <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Deterministic sample with weekday aggregation. The validation weeks and official evaluation file are excluded.</small></main></html>"""
    dest = path / "explore.html"
    dest.write_text(body, encoding="utf8")
    print("Open", dest)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "folder", type=Path, nargs="?", default=ROOT / "prepared" / "my-run"
    )
    report(ap.parse_args().folder)
