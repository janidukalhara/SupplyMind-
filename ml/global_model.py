"""Full-cohort forecast. Fit chronologically with weekly origins and freeze before scoring."""

from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import lightgbm as lgb
import json, sys, hashlib
from download import DATA, HASHES, verify

MODELS = Path(__file__).resolve().parents[1] / "models"


def read(split, days):
    path = DATA / f"{split}.parquet"
    verify(path, HASHES[path.name])
    cols = ["store_id", "product_id", "dt", "sale_amount", "stock_hour6_22_cnt"]
    pieces = []
    issues = {
        "hourly_count_mismatch": 0,
        "hourly_total_mismatch": 0,
        "missing_optional": 0,
    }
    for batch in pq.ParquetFile(path).iter_batches(batch_size=32768, use_threads=False):
        mat = batch.select(cols).to_pandas()
        if mat.isna().any().any():
            raise ValueError("Missing essential data")
        issues["missing_optional"] += sum(c.null_count for c in batch.columns)

        def arr(c):
            a = batch.column(c)
            if not np.all(a.value_lengths().to_numpy() == 24):
                raise ValueError("Hour count")
            return a.flatten().to_numpy().reshape(-1, 24)

        stock = arr("hours_stock_status")
        sales = arr("hours_sale")
        if (
            not np.isin(stock, [0, 1]).all()
            or not np.isfinite(sales).all()
            or (sales < 0).any()
        ):
            raise ValueError("Bad hourly data")
        issues["hourly_count_mismatch"] += int(
            (stock[:, 6:22].sum(1) != mat.stock_hour6_22_cnt).sum()
        )
        issues["hourly_total_mismatch"] += int(
            (abs(sales.sum(1) - mat.sale_amount) > 1e-6).sum()
        )
        mat["dt"] = pd.to_datetime(mat.dt)
        pieces.append(mat)
    df = pd.concat(pieces, ignore_index=True).sort_values(cols[:3])
    del pieces
    keys = df[["store_id", "product_id"]].to_numpy().reshape(-1, days, 2)
    ids = keys[:, 0, :].copy()
    if (
        ids.shape != (50000, 2)
        or not (keys == ids[:, None, :]).all()
        or len(np.unique(ids, axis=0)) != 50000
    ):
        raise ValueError("Unexpected keys")
    dates = df.dt.to_numpy().reshape(-1, days)
    if not np.all(dates == pd.date_range(df.dt.min(), periods=days).to_numpy()):
        raise ValueError("Duplicate date or missing day")
    y = df.sale_amount.to_numpy(dtype="float32").reshape(-1, days)
    o = df.stock_hour6_22_cnt.to_numpy(dtype="float32").reshape(-1, days)
    if not np.isfinite(y).all() or y.min() < 0 or o.max() > 16 or o.min() < 0:
        raise ValueError("Invalid target")
    print(split, len(df), issues, flush=True)
    return (
        ids,
        y,
        o,
        df.dt.max(),
        dict(
            issues,
            rows=len(df),
            zero_sales=int((y == 0).sum()),
            stockout_days=int((o > 0).sum()),
        ),
    )


def matrix(y, o, cutoff):
    # Exactly 28 days ending on the forecast origin, no future features.
    n = len(y)
    X = {}
    for prefix, m in [("sales", y), ("out", o)]:
        a = m[:, -28:]
        X[prefix + "_last"] = a[:, -1:]
        for w in (3, 7, 14, 28):
            X[f"{prefix}_{w}"] = a[:, -w:].mean(1, keepdims=True)
        X[prefix + "_stdev"] = a.std(1, keepdims=True)
        X[prefix + "_lag7"] = a[:, -7:]
        X[prefix + "_weekday"] = a.reshape(n, 4, 7).mean(1)
    X["volume_peak"] = y[:, -7:].max(1, keepdims=True)
    X["weekday"] = (pd.Timestamp(cutoff).weekday() + np.arange(1, 8)) % 7
    X["h"] = np.arange(1, 8)
    return pd.DataFrame(
        {
            k: np.broadcast_to(v, (n, 7)).reshape(-1).astype("float32")
            for k, v in X.items()
        }
    )


def metrics(y, p):
    d = p.astype(float) - y.astype(float)
    return dict(
        n=int(y.size),
        mae=float(abs(d).mean()),
        wape=float(100 * abs(d).sum() / y.astype(float).sum()),
        rmse=float(np.sqrt((d * d).mean())),
        bias=float(d.mean()),
    )


def fit():
    import gc

    keys, y, o, end, audit = read("train", 90)
    params = dict(
        objective="regression_l1",
        learning_rate=0.065,
        num_leaves=48,
        min_data_in_leaf=160,
        max_bin=127,
        deterministic=True,
        force_col_wise=True,
        verbosity=-1,
        num_threads=3,
        seed=42,
    )

    def run(last):
        windows = list(range(34, last - 6, 7))
        X = pd.concat(
            [
                matrix(y[:, :t], o[:, :t], end - pd.Timedelta(days=90 - t))
                for t in windows
            ],
            ignore_index=True,
        )
        labels = np.concatenate([y[:, t : t + 7].ravel() for t in windows])
        print("Training", X.shape, windows, flush=True)
        return lgb.train(params, lgb.Dataset(X, label=labels), num_boost_round=145)

    valid = run(83)
    vx = matrix(y[:, :83], o[:, :83], end - pd.Timedelta(days=7))
    vp = np.maximum(0, valid.predict(vx, num_threads=3)).reshape(-1, 7)
    radius = np.quantile(abs(vp - y[:, 83:]), 0.80, axis=0, method="higher")
    report = dict(
        train=audit,
        validation=metrics(y[:, 83:], vp),
        radius=radius.tolist(),
        params=params,
        fit_rows=2800000,
        cutoff=str(end.date()),
    )
    del valid, vx
    gc.collect()
    final = run(90)
    final.save_model(str(MODELS / "global.txt"))
    report["model_sha256"] = hashlib.sha256(
        (MODELS / "global.txt").read_bytes()
    ).hexdigest()
    p = np.maximum(0, final.predict(matrix(y, o, end), num_threads=3)).reshape(-1, 7)
    np.savez_compressed(DATA / "locked.npz", keys=keys, p=p, baseline=y[:, -7:])
    report["forecast_sha256"] = hashlib.sha256(
        (DATA / "locked.npz").read_bytes()
    ).hexdigest()
    (MODELS / "fit.json").write_text(json.dumps(report, indent=2))
    print(report)


def evaluate():
    report = json.loads((MODELS / "fit.json").read_text())
    lock = DATA / "locked.npz"
    if hashlib.sha256(lock.read_bytes()).hexdigest() != report["forecast_sha256"]:
        raise ValueError("Predictions changed")
    a = np.load(lock)
    ids, y, o, end, audit = read("eval", 7)
    if (
        not np.array_equal(a["keys"], ids)
        or (end - pd.Timestamp(report["cutoff"])).days != 7
    ):
        raise ValueError("Test alignment")
    seen = set(
        map(
            tuple,
            pd.read_csv(
                Path(__file__).parent / "prepared/reference/pairs.csv"
            ).to_numpy(),
        )
    )
    fresh = np.array([tuple(t) not in seen for t in ids])
    res = {"audit": audit}
    for key, mask in [
        ("all", np.ones(len(y), bool)),
        ("previously_unscored", fresh),
        ("original_sample", ~fresh),
        ("in_stock", o == 0),
    ]:
        res[key] = {name: metrics(y[mask], a[name][mask]) for name in ["p", "baseline"]}
    res["coverage"] = float((abs(a["p"] - y) <= np.array(report["radius"])).mean())
    print(res)
    (MODELS / "evaluation.json").write_text(json.dumps(res, indent=2))


if __name__ == "__main__":
    if sys.argv[1:] == ["fit"]:
        fit()
    elif sys.argv[1:] == ["score"]:
        evaluate()
    else:
        raise SystemExit("Choose fit or score")
