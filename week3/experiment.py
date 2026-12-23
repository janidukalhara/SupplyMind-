"""Recovery, eight controlled XGBoost trials, SHAP and a frozen prediction file."""

from core import (
    ROOT,
    K,
    F,
    EXTRA,
    ORIGINS,
    np,
    pd,
    xgb,
    sha,
    dump,
    features,
    adjust,
    estimates,
    masking,
    score,
    dm,
    explain,
    Path,
    load_model,
)
from prepare import clean
import argparse, itertools, json, tempfile, platform
from time import perf_counter
import pyarrow

# Candidate zero reproduces Week 2. Each point is tested with and without recovery.
GRID = [(5, 0.05, 140), (3, 0.05, 140), (5, 0.08, 90), (3, 0.08, 90)]


def train(data, rows, cols, depth, lr, rounds):
    params = dict(
        objective="reg:absoluteerror",
        eta=lr,
        max_depth=depth,
        min_child_weight=20,
        tree_method="hist",
        nthread=2,
        seed=42,
        device="cpu",
    )
    return xgb.train(params, dm(data.loc[rows], cols, True), num_boost_round=rounds)


def load_daily(src):
    audit = json.loads((src / "audit.json").read_text())
    file = src / "daily.parquet"
    if sha(file) != audit["prepared_sha256"] or audit["pairs"] != 100:
        raise ValueError("Use the Week 1 100-pair sample with its matching audit.")
    daily = clean(pd.read_parquet(file), 100)
    if str(daily.dt.max().date()) != "2024-06-25":
        raise ValueError("Unexpected dates")
    return daily, audit


def run(src, out):
    daily, audit = load_daily(src)
    prior = estimates(daily)
    method, mask_report, blocks = masking(daily, prior)
    mask_report.to_csv(out / "mask_scores.csv", index=False)
    blocks.to_csv(out / "mask_blocks.csv", index=False)
    print(mask_report.head(3).to_string(index=False), "\nRecovery:", method, flush=True)
    d = adjust(daily, method, prior)
    d[
        K
        + ["dt", "sale_amount", "stock_hour6_22_cnt", "extra", "adjusted", "unresolved"]
    ].to_csv(out / "recovery.csv", index=False)
    z = features(d)
    validation = []
    for origin in ORIGINS:
        c = d.dt.min() + pd.Timedelta(days=origin - 1)
        fit = z.target.le(c) & z.actual.notna()
        v = z.loc[z.dt.eq(c)]
        if (
            len(v) != 700
            or v.actual.isna().any()
            or v.target.min() <= c
            or z.loc[fit, "target"].max() > c
        ):
            raise ValueError("Invalid time boundary")
        for kind, frame in (("train", z.loc[fit]), ("validation", v)):
            w1 = pd.read_parquet(src / f"{kind}_{origin}.parquet")
            pd.testing.assert_frame_equal(
                frame[w1.columns].reset_index(drop=True),
                w1.reset_index(drop=True),
                check_dtype=False,
                check_exact=False,
                rtol=1e-8,
                atol=1e-10,
            )
        validation.append((origin, fit, v))
    results = []
    folds = []
    candidates = {}
    oof = {}
    for idx, (depth, lr, rounds) in enumerate(GRID):
        for enhanced in (False, True):
            name = ("recovered" if enhanced else "raw") + f"_{idx}"
            cols = F + EXTRA if enhanced else F
            candidates[name] = (cols, depth, lr, rounds)
            frames = []
            for origin, fit, v in validation:
                model = train(z, fit, cols, depth, lr, rounds)
                p = np.maximum(model.predict(dm(v, cols)).astype(float), 0)
                frame = v[
                    K + ["dt", "target", "h", "actual", "target_oos", "week"]
                ].copy()
                frame["forecast"] = p
                frame["fold"] = origin
                frames.append(frame)
                folds.append(dict(trial=name, fold=origin, **score(v.actual, p)))
            val = pd.concat(frames, ignore_index=True)
            oof[name] = val
            av = val.loc[val.target_oos.eq(0)]
            row = dict(
                trial=name,
                mode=name.split("_")[0],
                depth=depth,
                eta=lr,
                rounds=rounds,
                **score(val.actual, val.forecast),
                available_wape=score(av.actual, av.forecast)["wape_pct"],
            )
            results.append(row)
            print(name, round(row["wape_pct"], 5), flush=True)
    board = pd.DataFrame(results).sort_values(["wape_pct", "rmse", "trial"])
    board.to_csv(out / "trials.csv", index=False)
    pd.DataFrame(folds).to_csv(out / "folds.csv", index=False)
    champion = board.iloc[0].trial
    best_aware = board.query("mode == 'recovered'").iloc[0].trial
    cols, depth, lr, rounds = candidates[champion]
    chosen = oof[champion]
    chosen.to_csv(out / "validation.csv", index=False)
    # Empirical residual bands, calibrated only on the winning validation predictions.
    radii = {
        str(h): float(np.quantile(abs(a.actual - a.forecast), 0.8, method="higher"))
        for h, a in chosen.groupby("h")
    }
    cutoff = d.dt.max()
    fit = z.target.le(cutoff) & z.actual.notna()
    future = z.loc[z.dt.eq(cutoff)].copy()
    week2 = pd.read_csv(
        ROOT / "week2/results/next7.csv",
        parse_dates=["dt", "target"],
        float_precision="round_trip",
    )
    future = future.merge(
        week2[K + ["dt", "target", "forecast"]].rename(columns={"forecast": "week2"}),
        on=K + ["dt", "target"],
        how="left",
        validate="one_to_one",
    )
    if len(future) != 700 or future.week2.isna().any() or future.actual.notna().any():
        raise ValueError("Check original Week 2 reference data.")
    final = train(z, fit, cols, depth, lr, rounds)
    final.save_model(out / "model.ubj")
    margin, contributions = explain(final, future, cols)
    pred = future[K + ["dt", "target", "h", "week", "week2"]].copy()
    pred["selected"] = np.maximum(0, margin.astype(float))
    if champion != best_aware:
        ac, *ap = candidates[best_aware]
        aware = train(z, fit, ac, *ap)
        pred["best_recovered"] = np.maximum(
            0, aware.predict(dm(future, ac)).astype(float)
        )
    r = pred.h.map(lambda h: radii[str(h)])
    pred["low80"] = (pred.selected - r).clip(lower=0)
    pred["high80"] = pred.selected + r
    pred.to_csv(out / "locked_predictions.csv", index=False)
    local = future[K + ["target", "h"]].copy()
    local["base"] = contributions[:, -1]
    local["raw_prediction"] = margin
    for j, name in enumerate(cols):
        local["shap_" + name] = contributions[:, j]
    local.to_csv(out / "shap_local.csv", index=False)
    pd.DataFrame(
        {"feature": cols, "mean_abs_shap": np.abs(contributions[:, :-1]).mean(axis=0)}
    ).sort_values("mean_abs_shap", ascending=False).to_csv(
        out / "shap_global.csv", index=False
    )
    first = d.iloc[0]
    dump(
        out / "request.json",
        dict(
            store_id=int(first.store_id),
            product_id=int(first.product_id),
            history=[
                dict(
                    date=str(t.dt.date()),
                    sales=np.array(t.hours_sale).tolist(),
                    stockout=np.asarray(t.hours_stock_status, dtype=int).tolist(),
                )
                for t in d.iloc[:90].itertuples()
            ],
        ),
    )
    spec = dict(
        dataset=audit["dataset"],
        source_revision=audit["revision"],
        daily_hash=audit["prepared_sha256"],
        rule="Lowest pooled validation WAPE, then RMSE, then name. No selection on final labels.",
        winner=champion,
        best_recovered=best_aware,
        method=method,
        features=cols,
        depth=depth,
        eta=lr,
        rounds=rounds,
        objective="reg:absoluteerror",
        seed=42,
        min_child_weight=20,
        cutoff=str(cutoff.date()),
        training_rows=int(fit.sum()),
        band_radius=radii,
        validation_n=len(chosen),
        sha_explanation="Exact native TreeSHAP on raw margins before nonnegative clipping.",
        versions=dict(
            python=platform.python_version(),
            pandas=pd.__version__,
            xgboost=xgb.__version__,
            numpy=np.__version__,
            pyarrow=pyarrow.__version__,
        ),
        files={p.name: sha(p) for p in sorted(out.iterdir()) if p.is_file()},
    )
    dump(out / "freeze.json", spec)
    _, copy = load_model(out)
    np.testing.assert_allclose(
        copy.predict(dm(future, cols)), margin, rtol=1e-6, atol=1e-6
    )
    print("Frozen", champion, "with", len(pred), "predictions. Final labels not read.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "ml/prepared/my-run")
    parser.add_argument("--out", type=Path, default=ROOT / "ml/runs/week3-01")
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Output already exists. Choose a new --out.")
    if not (args.data / "audit.json").is_file():
        parser.error("Try --data ml/prepared/reference")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
        path = Path(tmp) / "result"
        path.mkdir()
        run(args.data, path)
        path.rename(args.out)
