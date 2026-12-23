"""SupplyMind AI | first chronological experiment. See README before using real data."""

import os

for var in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[var] = "2"
import argparse, hashlib, json, random
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from sklearn.ensemble import HistGradientBoostingRegressor

K = ["store_id", "product_id"]
COLS = K + ["dt", "sale_amount", "stock_hour6_22_cnt"]
F = ["last", "week", "mean7", "mean28", "oos7", "h", "weekday"]
SEED = 42


def sample(path, n, chosen=None):
    """Two scans keep full histories, without loading all the hourly arrays."""
    f = pq.ParquetFile(path)
    if chosen is None:
        pairs = set()
        for batch in f.iter_batches(columns=K, batch_size=65536):
            pairs.update(
                batch.to_pandas().drop_duplicates().itertuples(index=False, name=None)
            )
        chosen = random.Random(SEED).sample(sorted(pairs), n)
    keys = pd.DataFrame(chosen, columns=K)
    pieces = []
    for batch in f.iter_batches(columns=COLS, batch_size=65536):
        pieces.append(batch.to_pandas().merge(keys, on=K, how="inner"))
    return pd.concat(pieces, ignore_index=True), chosen


def synthetic(n):
    rand = np.random.default_rng(SEED)
    rows = []
    days = pd.date_range("2024-01-01", periods=90)
    for i in range(n):
        for day in days:
            oos = int(rand.choice([0, 0, 0, 0, 4, 8]))
            demand = rand.poisson(3 + (i % 8) + 5 * (day.weekday() >= 5))
            rows.append(
                [i // 10, i % 10, day, float(round(demand * (16 - oos) / 16)), oos]
            )
    return pd.DataFrame(rows, columns=COLS)


def validate(df, n, days=90):
    x = df[COLS].copy()
    x["dt"] = pd.to_datetime(x.dt, errors="raise").dt.normalize()
    if x.isna().any().any() or x.duplicated(K + ["dt"]).any():
        raise ValueError(
            "Missing value or duplicate key. Inspect rather than silently filling."
        )
    if (
        not np.isfinite(x.sale_amount).all()
        or (x.sale_amount < 0).any()
        or not x.stock_hour6_22_cnt.isin(range(17)).all()
    ):
        raise ValueError("Invalid sales or stockout count.")
    sizes = x.groupby(K).size()
    if (
        len(sizes) != n
        or not sizes.eq(days).all()
        or (x.dt.max() - x.dt.min()).days != days - 1
    ):
        raise ValueError(
            "Expected aligned, complete daily histories. Check keys, dates and release."
        )
    return x.sort_values(K + ["dt"]).reset_index(drop=True)


def design(x):
    # An origin is the END of the last fully observed day. No future covariates.
    g = x.groupby(K, sort=False)
    base = x[K + ["dt"]].copy()
    base["last"] = x.sale_amount
    for d in (7, 28):
        base[f"mean{d}"] = g.sale_amount.transform(lambda s: s.rolling(d).mean())
    base["oos7"] = g.stock_hour6_22_cnt.transform(lambda s: s.rolling(7).sum())
    frames = []
    for h in range(1, 8):
        a = base.copy()
        a["h"] = h
        a["target"] = a.dt + pd.Timedelta(days=h)
        a["weekday"] = a.target.dt.dayofweek
        a["week"] = g.sale_amount.shift(7 - h)
        a["actual"] = g.sale_amount.shift(-h)
        a["target_oos"] = g.stock_hour6_22_cnt.shift(-h)
        frames.append(a.dropna(subset=F))
    return pd.concat(frames, ignore_index=True)


def forecast(z, cutoff):
    train = z.loc[z.target.le(cutoff) & z.actual.notna()]
    test = z.loc[z.dt.eq(cutoff)].copy()
    model = HistGradientBoostingRegressor(
        max_iter=80,
        learning_rate=0.07,
        max_leaf_nodes=15,
        early_stopping=False,
        random_state=SEED,
    )
    model.fit(train[F], train.actual)
    test["boosted"] = np.maximum(0, model.predict(test[F]))
    return test


def metric(t, pred):
    y = t.actual.to_numpy()
    if not len(y):
        return {"n": 0, "mae": None, "wape_pct": None}
    err = np.abs(y - t[pred].to_numpy())
    return {
        "n": len(y),
        "mae": float(err.mean()),
        "wape_pct": float(100 * err.sum() / y.sum()) if y.sum() > 0 else None,
    }


def score(t):
    return {
        k: {m: metric(v, m) for m in ["week", "boosted"]}
        for k, v in [("all_sales", t), ("in_stock_06_22", t.loc[t.target_oos.eq(0)])]
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--train", type=Path, help="FreshRetailNet train.parquet. Omit for synthetic."
    )
    p.add_argument("--pairs", type=int, default=20)
    p.add_argument("--out", type=Path, default=Path("runs/smoke"))
    args = p.parse_args()
    if not 1 <= args.pairs <= 500:
        p.error("Choose 1 to 500 pairs.")
    if args.out.exists():
        p.error("Use a new output directory to preserve earlier runs.")
    if args.train:
        x, _ = sample(args.train, args.pairs)
        source = "Dingdong-Inc/FreshRetailNet-50K (normalised sales)"
        with args.train.open("rb") as fp:
            sha = hashlib.file_digest(fp, "sha256").hexdigest()
    else:
        x = synthetic(args.pairs)
        source = "SYNTHETIC smoke test only"
        sha = None
    x = validate(x, args.pairs)
    z = design(x)
    folds = []
    for d in (69, 76, 83):
        t = forecast(z, x.dt.min() + pd.Timedelta(days=d - 1))
        if len(t) != 7 * args.pairs or t.actual.isna().any():
            raise ValueError("Broken validation fold")
        folds.append(t)
    valid = pd.concat(folds, ignore_index=True)
    metrics = {
        "source": source,
        "train_sha256": sha,
        "seed": SEED,
        "pairs": args.pairs,
        "features": F,
        "folds": {str(t.dt.iloc[0].date()): score(t) for t in folds},
        "pooled": score(valid),
    }
    future = forecast(z, x.dt.max())[K + ["dt", "target", "h", "week", "boosted"]]
    args.out.mkdir(parents=True)
    x.to_parquet(args.out / "sample.parquet", index=False)
    valid.to_csv(args.out / "validation.csv", index=False)
    future.to_csv(args.out / "next7.csv", index=False)
    (args.out / "metrics.json").write_text(
        json.dumps(metrics, indent=2, allow_nan=False), encoding="utf8"
    )
    print(source, "\n", json.dumps(metrics["pooled"], indent=2), "\nSaved", args.out)


if __name__ == "__main__":
    main()
