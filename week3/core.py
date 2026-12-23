"""Shared feature and inference code for the 100-pair Week 3 experiment."""

import os

for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[key] = "2"
from pathlib import Path
import hashlib, json, sys
import numpy as np
import pandas as pd
import xgboost as xgb

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "ml"))
from run import K, F, design

EXTRA = ["adjusted_last", "adjusted_week", "adjusted7", "adjusted28", "unresolved7"]
ORIGINS = (69, 76, 83)


def dump(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False), encoding="utf8")


def sha(p):
    with p.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def estimates(daily):
    """Per-hour estimates from earlier days in the same store-product history only."""
    sales = np.stack(daily.hours_sale).astype(float)[:, 6:22]
    flags = np.stack(daily.hours_stock_status)[:, 6:22].astype(bool)
    available = pd.DataFrame(np.where(flags, np.nan, sales))
    keys = [daily[c] for c in K]

    def past(by, kind, n=1):
        groups = available.groupby(by, sort=False)
        win = groups.shift(1).groupby(by, sort=False).expanding(min_periods=n)
        return (
            getattr(win, kind)()
            .reset_index(level=list(range(len(by))), drop=True)
            .sort_index()
        )

    same = past(keys + [daily.dt.dt.dayofweek], "median", 3)
    return (
        sales,
        flags,
        {
            "median": same.fillna(past(keys, "median")).to_numpy(),
            "mean": past(keys, "mean").to_numpy(),
        },
    )


def masking(daily, est):
    # Each isolated block is independent. Estimators never see ANY current-day hours.
    sales, flags, preds = est
    day = (daily.dt - daily.dt.min()).dt.days.to_numpy() + 1
    ok = np.flatnonzero((day >= 29) & (day <= 69) & ~flags.any(axis=1))
    rng = np.random.default_rng(42)
    rows = []
    for i in ok:
        for w in (2, 4, 6):
            start = int(rng.integers(0, 17 - w))
            block = slice(start, start + w)
            rows.append(
                [
                    i,
                    w,
                    6 + start,
                    sales[i, block].sum(),
                    0.0,
                    *[np.nansum(p[i, block]) for p in preds.values()],
                ]
            )
    values = pd.DataFrame(
        rows, columns=["row", "hours", "start", "actual", "zero", *preds]
    )
    stats = []
    for w in (0, 2, 4, 6):
        data = values if w == 0 else values[values.hours == w]
        for name in ("zero", *preds):
            err = data[name] - data.actual
            stats.append(
                dict(
                    hours=w,
                    method=name,
                    blocks=len(data),
                    block_mae=err.abs().mean(),
                    bias=err.mean(),
                )
            )
    result = pd.DataFrame(stats)
    best = (
        result[(result.hours == 0) & (result.method != "zero")]
        .sort_values("block_mae")
        .iloc[0]
        .method
    )
    return best, result, values


def adjust(daily, method, est=None):
    sales, flags, preds = est if est is not None else estimates(daily)
    forecast = preds[method]
    # Never reduce observed sales. No prior observation means no invented sale.
    missing = flags & np.isnan(forecast)
    extra = np.where(flags & ~missing, np.maximum(forecast - sales, 0), 0)
    out = daily.copy()
    out["extra"] = extra.sum(axis=1)
    out["adjusted"] = out.sale_amount + out.extra
    out["unresolved"] = missing.sum(axis=1)
    return out


def features(d):
    # Preserve original Week 1 labels. Only historical features may be adjusted.
    z = design(d)
    g = d.groupby(K, sort=False)
    base = d[K + ["dt"]].copy()
    base["adjusted_last"] = d.adjusted
    for n in (7, 28):
        base[f"adjusted{n}"] = g.adjusted.transform(lambda s: s.rolling(n).mean())
    base["unresolved7"] = g.unresolved.transform(lambda s: s.rolling(7).sum())
    z = z.merge(base, on=K + ["dt"], validate="many_to_one")
    lag = d[K + ["dt", "adjusted"]].rename(
        columns={"dt": "target", "adjusted": "adjusted_week"}
    )
    lag["target"] = lag.target + pd.Timedelta(days=7)
    z = z.merge(lag, on=K + ["target"], validate="many_to_one")
    if not np.isfinite(z[F + EXTRA]).all().all():
        raise ValueError("Missing forecast features")
    return z.sort_values(K + ["dt", "h"]).reset_index(drop=True)


def score(y, p):
    y = np.asarray(y, dtype=float)
    e = np.asarray(p, dtype=float) - y
    if not len(y) or not np.isfinite(e).all():
        raise ValueError("Bad scores")
    return dict(
        n=len(y),
        wape_pct=float(100 * abs(e).sum() / y.sum()) if y.sum() > 0 else None,
        mae=float(abs(e).mean()),
        rmse=float(np.sqrt((e**2).mean())),
        bias=float(e.mean()),
    )


def dm(rows, cols, train=False):
    return xgb.DMatrix(rows[cols], label=rows.actual if train else None, nthread=2)


def explain(model, frame, cols):
    x = dm(frame, cols)
    margin = model.predict(x, output_margin=True)
    shap = model.predict(x, pred_contribs=True, approx_contribs=False)
    np.testing.assert_allclose(shap.sum(axis=1), margin, rtol=2e-5, atol=2e-5)
    return margin, shap


def verified(folder):
    spec = json.loads((folder / "freeze.json").read_text(encoding="utf8"))
    for file, expected in spec["files"].items():
        if sha(folder / file) != expected:
            raise ValueError("Frozen file changed: " + file)
    return spec


def load_model(folder):
    spec = verified(folder)
    model = xgb.Booster(params={"nthread": 2})
    model.load_model(folder / "model.ubj")
    if model.feature_names != spec["features"]:
        raise ValueError("Feature mismatch")
    return spec, model
