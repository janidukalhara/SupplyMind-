"""SupplyMind AI Week 2. Compare three fixed candidates, refit, save and verify.
Run from the project root. Never opens the official evaluation file.
"""

import os

for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[k] = "2"
import argparse
import hashlib
import json
import platform
import sys
import tempfile
from pathlib import Path
from time import perf_counter

import lightgbm as lgb
import numpy as np
import pandas as pd
import pyarrow
import xgboost as xgb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml"))
from run import F, K, design, validate
from prepare import splits

NAMES = ["Seasonal Naive", "LightGBM", "XGBoost"]
FEATURES = ["last", "week", "mean7", "mean28", "oos7", "h", "weekday"]
ROUNDS = 140
LGB = dict(
    objective="regression_l1",
    learning_rate=0.05,
    num_leaves=31,
    max_depth=5,
    min_data_in_leaf=20,
    num_threads=2,
    verbosity=-1,
    force_col_wise=True,
    deterministic=True,
    seed=42,
)
XGB = dict(
    objective="reg:absoluteerror",
    eta=0.05,
    max_depth=5,
    min_child_weight=20,
    tree_method="hist",
    nthread=2,
    seed=42,
    device="cpu",
)
POLICY = "Rank by pooled WAPE. Exact ties prefer lower RMSE then the fixed model order."


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def check_data(src):
    audit = json.loads((src / "audit.json").read_text(encoding="utf8"))
    if F != FEATURES or audit["feature_columns"] != FEATURES:
        raise ValueError("Expected the seven Week 1 features, in order.")
    path = src / "daily.parquet"
    if sha(path) != audit["prepared_sha256"]:
        raise ValueError("daily.parquet and audit.json do not match.")
    daily = validate(pd.read_parquet(path), audit["pairs"])
    batches = []
    for day, cutoff, expected_train, expected_valid in splits(daily):
        pair = []
        for name, expected in [
            ("train", expected_train),
            ("validation", expected_valid),
        ]:
            data = pd.read_parquet(src / f"{name}_{day}.parquet").reset_index(drop=True)
            # Independently regenerate from the source to detect misaligned labels and stale splits.
            pd.testing.assert_frame_equal(
                data,
                expected.reset_index(drop=True),
                check_dtype=False,
                check_exact=False,
                atol=1e-10,
                rtol=1e-8,
            )
            if not np.isfinite(data[FEATURES + ["actual"]].to_numpy()).all():
                raise ValueError("Non-finite training or validation value.")
            pair.append(data)
        tr, va = pair
        if (
            tr.target.max() > cutoff
            or va.target.min() <= cutoff
            or va.duplicated(K + ["h"]).any()
            or va.dt.nunique() != 1
            or len(va) != len(daily) // 90 * 7
        ):
            raise ValueError("Invalid fold boundaries or duplicate forecasts.")
        print(
            f"Day {day} | cutoff {cutoff.date()} | fit {len(tr):,} | validate {len(va):,}"
        )
        batches.append((day, tr, va))
    return audit, daily, batches


def fit(name, rows):
    if name == NAMES[0]:
        return None
    X = rows[FEATURES]
    y = rows.actual
    if name == NAMES[1]:
        return lgb.train(LGB, lgb.Dataset(X, label=y), num_boost_round=ROUNDS)
    if name == NAMES[2]:
        return xgb.train(
            XGB, xgb.DMatrix(X, label=y, nthread=2), num_boost_round=ROUNDS
        )
    raise ValueError(name)


def predict(name, model, frame):
    X = frame[FEATURES]
    if name == NAMES[0]:
        p = X.week.to_numpy()
    elif name == NAMES[1]:
        p = model.predict(X, num_threads=2)
    else:
        p = model.predict(xgb.DMatrix(X, nthread=2))
    if not np.isfinite(p).all():
        raise ValueError("Non-finite prediction.")
    return np.maximum(0, np.asarray(p, dtype=float))


def scores(y, p):
    y = np.asarray(y, dtype=float)
    err = np.asarray(p, dtype=float) - y
    if not len(y):
        raise ValueError("Empty evaluation slice")
    return dict(
        n=len(y),
        mae=float(np.abs(err).mean()),
        rmse=float(np.sqrt((err**2).mean())),
        wape_pct=float(100 * np.abs(err).sum() / y.sum()) if y.sum() > 0 else None,
        bias=float(err.mean()),
    )


def summarize(frame):
    return pd.DataFrame(
        [dict(model=name, **scores(frame.actual, frame[name])) for name in NAMES]
    )


def select(t):
    if t.wape_pct.isna().any():
        raise ValueError("Undefined pooled WAPE.")
    return t.sort_values(["wape_pct", "rmse"], kind="stable").iloc[0].model


def compare(daily, batches):
    forecasts = []
    runtimes = []
    for day, tr, va in batches:
        out = va[K + ["dt", "target", "h", "actual"]].copy()
        out["fold"] = day
        for name in NAMES:
            t = perf_counter()
            model = fit(name, tr)
            mid = perf_counter()
            out[name] = predict(name, model, va)
            runtimes.append(
                dict(
                    fold=day, model=name, fit_s=mid - t, predict_s=perf_counter() - mid
                )
            )
        forecasts.append(out)
    pooled = pd.concat(forecasts, ignore_index=True)
    if pooled.duplicated(K + ["target"]).any():
        raise ValueError("Repeated validation targets.")
    # Evaluation-only availability data. Never fed into either tree model.
    flags = daily[K + ["dt", "stock_hour6_22_cnt"]].rename(columns={"dt": "target"})
    pooled = pooled.merge(flags, on=K + ["target"], validate="one_to_one", how="left")
    if pooled.stock_hour6_22_cnt.isna().any():
        raise ValueError("Missing group status.")
    pooled["availability"] = np.where(
        pooled.stock_hour6_22_cnt > 0, "stockout", "no recorded stockout"
    )
    return pooled, pd.DataFrame(runtimes)


def refit(daily, best, out):
    full = design(daily)
    last = daily.dt.max()
    rows = full.loc[full.target.le(last) & full.actual.notna()]
    future = full.loc[full.dt.eq(last), K + ["dt", "target"] + FEATURES].sort_values(
        K + ["h"]
    )
    if len(future) != 7 * (len(daily) // 90) or not future.target.gt(last).all():
        raise ValueError("Incorrect final horizon.")
    model = fit(best, rows)
    pred = predict(best, model, future)
    if best == NAMES[1]:
        file = out / "selected.txt"
        model.save_model(str(file))
        saved = lgb.Booster(model_file=str(file))
    elif best == NAMES[2]:
        file = out / "selected.ubj"
        model.save_model(str(file))
        saved = xgb.Booster(params={"nthread": 2})
        saved.load_model(file)
    else:
        file = out / "selected.json"
        file.write_text(json.dumps({"feature": "week"}), encoding="utf8")
        saved = None
    np.testing.assert_allclose(pred, predict(best, saved, future), rtol=1e-6, atol=1e-8)
    final = future[K + ["dt", "target", "h"]].copy()
    final["model"] = best
    final["forecast"] = pred
    final["seasonal_naive"] = future.week
    final.to_csv(out / "next7.csv", index=False)
    future.to_csv(out / "next7_inputs.csv", index=False)
    return dict(
        cutoff=str(last.date()),
        rows=len(rows),
        forecasts=len(final),
        filename=file.name,
        sha256=sha(file),
        reload_verified=True,
    )


def execute(src, out):
    start = perf_counter()
    audit, daily, batches = check_data(src)
    pooled, timing = compare(daily, batches)
    t = summarize(pooled)
    best = select(t)
    base = t.iloc[0].wape_pct
    t["relative_wape_reduction_pct"] = (
        100 * (1 - t.wape_pct / base) if base > 0 else np.nan
    )
    t.to_csv(out / "leaderboard.csv", index=False)
    pooled.to_csv(out / "predictions.csv", index=False)
    timing.to_csv(out / "timing.csv", index=False)
    for col in ("fold", "h", "availability"):
        parts = [summarize(g).assign(**{col: key}) for key, g in pooled.groupby(col)]
        pd.concat(parts).to_csv(out / f"by_{col}.csv", index=False)
    print(t.to_string(index=False, float_format=lambda x: f"{x:.5f}"))
    print("Selected by pooled WAPE:", best)
    result = refit(daily, best, out)
    record = dict(
        dataset=audit["dataset"],
        revision=audit["revision"],
        pairs=audit["pairs"],
        features=FEATURES,
        unit="normalised observed sales",
        policy=POLICY,
        selected=best,
        models={"Seasonal Naive": "week", "LightGBM": LGB, "XGBoost": XGB},
        rounds=ROUNDS,
        python=platform.python_version(),
        platform=platform.system(),
        pandas=pd.__version__,
        numpy=np.__version__,
        pyarrow=pyarrow.__version__,
        xgboost=xgb.__version__,
        lightgbm=lgb.__version__,
        source_files={
            f.name: sha(f)
            for f in sorted(src.glob("*.parquet"))
            if f.name.startswith(("daily.", "train_", "validation_"))
        },
        refit=result,
        evaluation_file_used=False,
        wall_time_seconds=round(perf_counter() - start, 3),
    )
    (out / "selection.json").write_text(
        json.dumps(record, indent=2, allow_nan=False), encoding="utf8"
    )
    print("Refit and reload verified.", result["forecasts"], "forecasts saved.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", type=Path, default=ROOT / "ml/prepared/my-run")
    ap.add_argument("--out", type=Path, default=ROOT / "ml/runs/week2-01")
    ap.add_argument(
        "--check", action="store_true", help="Check folds without training."
    )
    a = ap.parse_args()
    if not (a.data / "audit.json").exists():
        ap.error("Run Week 1 preparation or use --data ml/prepared/reference")
    if a.check:
        check_data(a.data)
        print("PASS. All three folds agree with daily history.")
    else:
        if a.out.exists():
            ap.error(
                "This output already exists. Use --out ml/runs/week2-02 or another new folder."
            )
        a.out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=a.out.parent) as folder:
            path = Path(folder) / "result"
            path.mkdir()
            execute(a.data, path)
            path.rename(a.out)
        print("Saved", a.out)
