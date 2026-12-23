"""Week 1. Read training data only, audit whole daily histories, export features."""

from run import K, F, SEED, validate, design
from download import DATA, ROOT, HASHES, REVISION, verify, digest
import argparse
import json
import platform
import random
import tempfile
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq


def extract(path, n):
    file = pq.ParquetFile(path)
    if file.metadata.num_rows != 4_500_000:
        raise ValueError("Check the release. Expected 4,500,000 training records.")
    print("Pass 1/2 - collecting distinct store-product keys", flush=True)
    keys = set()
    for batch in file.iter_batches(columns=K, batch_size=65536, use_threads=False):
        keys.update(
            batch.to_pandas().drop_duplicates().itertuples(index=False, name=None)
        )
    if len(keys) != 50000:
        raise ValueError("Unexpected number of distinct pairs.")
    selected = random.Random(SEED).sample(sorted(keys), n)
    target = pd.MultiIndex.from_tuples(selected, names=K)
    print("Pass 2/2 - filtering rows for", n, "complete histories", flush=True)
    chunks = []
    for batch in file.iter_batches(batch_size=16384, use_threads=False):
        ids = pd.MultiIndex.from_arrays(
            [batch.column(c).to_numpy() for c in K], names=K
        )
        keep = ids.isin(target)
        if keep.any():
            chunks.append(batch.filter(pa.array(keep)).to_pandas())
    return pd.concat(chunks, ignore_index=True)


def clean(frame, n):
    df = frame.copy()
    df["dt"] = pd.to_datetime(df["dt"], errors="raise").dt.normalize()
    df = df.sort_values(K + ["dt"]).reset_index(drop=True)
    if df.isna().any().any():
        raise ValueError("Null field detected. Inspect inputs before training.")
    validate(df, n, days=90)  # fails on gaps, duplicates, bad counts or invalid sales
    if not np.isfinite(df.select_dtypes(include="number")).all().all():
        raise ValueError("Non-finite numeric field.")
    if (
        not df.hours_sale.map(len).eq(24).all()
        or not df.hours_stock_status.map(len).eq(24).all()
    ):
        raise ValueError("Expected exactly 24 hourly values per array.")
    hourly = np.stack(df.hours_sale).astype(float)
    flags = np.stack(df.hours_stock_status)
    if (
        not np.isfinite(hourly).all()
        or (hourly < 0).any()
        or not np.isin(flags, [0, 1]).all()
    ):
        raise ValueError("Invalid hourly sales or stock flags.")
    if not np.array_equal(flags[:, 6:22].sum(axis=1), df.stock_hour6_22_cnt):
        raise ValueError("Stockout window does not reconcile.")
    if not np.allclose(hourly.sum(axis=1), df.sale_amount, atol=1e-6, rtol=0):
        raise ValueError("Daily and hourly sales do not reconcile.")
    df["had_stockout_06_22"] = df.stock_hour6_22_cnt.gt(0)
    df["zero_sales"] = df.sale_amount.eq(0)
    return df


def splits(df):
    z = design(df)
    # Use only F for modelling. Dates, keys, actual and target_oos are metadata/labels.
    z = z[K + ["dt", "target"] + F + ["actual"]]
    z = z.sort_values(K + ["dt", "h"]).reset_index(drop=True)
    for origin in (69, 76, 83):
        cutoff = df.dt.min() + pd.Timedelta(days=origin - 1)
        fit = z[z.target.le(cutoff)].copy()
        valid = z[z.dt.eq(cutoff)].copy()
        if (
            fit.actual.isna().any()
            or valid.actual.isna().any()
            or len(valid) != len(df) // 90 * 7
            or not valid.target.gt(cutoff).all()
            or not fit.target.le(cutoff).all()
        ):
            raise ValueError("Unsafe time split.")
        yield origin, cutoff, fit, valid


def save(df, folder):
    pairs = df[K].drop_duplicates()
    pairs.to_csv(folder / "pairs.csv", index=False)
    df.to_parquet(folder / "daily.parquet", index=False)
    simple = df.drop(columns=["hours_sale", "hours_stock_status"])
    simple.to_csv(folder / "daily_preview.csv", index=False)
    day = simple.groupby("dt").agg(
        normalised_sales=("sale_amount", "sum"),
        zero_rows=("zero_sales", "sum"),
        stockout_rows=("had_stockout_06_22", "sum"),
    )
    day.to_csv(folder / "by_day.csv")
    # Keep validation weeks out of exploration used to choose features.
    history = df[df.dt < df.dt.min() + pd.Timedelta(days=69)]
    hist = history.groupby(history.dt.dt.dayofweek).agg(
        mean_sales=("sale_amount", "mean"),
        share_with_stockout=("had_stockout_06_22", "mean"),
    )
    hist.index = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    hist.to_csv(folder / "weekday_train_only.csv", index_label="weekday")
    folds = []
    for origin, cutoff, train, val in splits(df):
        train.to_parquet(folder / f"train_{origin}.parquet", index=False)
        val.to_parquet(folder / f"validation_{origin}.parquet", index=False)
        folds.append(
            dict(
                day=origin,
                cutoff=str(cutoff.date()),
                train_rows=len(train),
                validation_rows=len(val),
                first_target=str(val.target.min().date()),
                last_target=str(val.target.max().date()),
            )
        )
    audit = dict(
        dataset="Dingdong-Inc/FreshRetailNet-50K",
        revision=REVISION,
        licence="https://creativecommons.org/licenses/by/4.0/",
        source_train_sha256=HASHES["train.parquet"],
        seed=SEED,
        source_rows=4500000,
        rows=len(df),
        pairs=len(pairs),
        stores=int(df.store_id.nunique()),
        products=int(df.product_id.nunique()),
        start=str(df.dt.min().date()),
        end=str(df.dt.max().date()),
        zero_sales=int(df.zero_sales.sum()),
        rows_with_stockout_06_22=int(df.had_stockout_06_22.sum()),
        stockout_hours_06_22=int(df.stock_hour6_22_cnt.sum()),
        nulls=int(df.isna().sum().sum()),
        duplicate_keys=int(df.duplicated(K + ["dt"]).sum()),
        rows_dropped_in_cleaning=0,
        hourly_checks="passed",
        feature_columns=F,
        label="actual",
        unit="normalised observed sales",
        splits=folds,
        versions=dict(
            python=platform.python_version(),
            numpy=np.__version__,
            pandas=pd.__version__,
            pyarrow=pa.__version__,
        ),
        prepared_sha256=digest(folder / "daily.parquet"),
    )
    (folder / "audit.json").write_text(json.dumps(audit, indent=2), encoding="utf8")
    return audit


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--pairs", type=int, default=100, choices=range(1, 501), metavar="1..500"
    )
    p.add_argument("--out", type=Path, default=ROOT / "prepared" / "my-run")
    p.add_argument(
        "--offline",
        action="store_true",
        help="Rebuild from the included 100-pair real sample.",
    )
    args = p.parse_args()
    out = args.out.resolve()
    if out.exists():
        p.error("Choose a fresh --out folder. Existing runs are preserved.")
    if args.offline:
        if args.pairs != 100:
            p.error("The included sample contains exactly 100 pairs.")
        source = ROOT / "prepared" / "reference"
        report = json.loads((source / "audit.json").read_text(encoding="utf8"))
        verify(source / "daily.parquet", report["prepared_sha256"])
        raw = pd.read_parquet(source / "daily.parquet")
    else:
        path = DATA / "train.parquet"
        if not path.exists():
            p.error("Run download.py first, or choose --offline.")
        verify(path, HASHES[path.name])
        raw = extract(path, args.pairs)
    data = clean(raw, args.pairs)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        work = Path(tmp) / "result"
        work.mkdir()
        report = save(data, work)
        work.rename(out)
    print(
        "PASS",
        report["pairs"],
        "pairs,",
        report["rows"],
        "daily rows,",
        report["zero_sales"],
        "zero-sales rows,",
        report["rows_with_stockout_06_22"],
        "rows with a stockout in 06:00-22:00",
    )
    for item in report["splits"]:
        print(
            "End of day",
            item["day"],
            "| train",
            item["train_rows"],
            "| validation",
            item["validation_rows"],
        )
    print("Saved", out)


if __name__ == "__main__":
    main()
