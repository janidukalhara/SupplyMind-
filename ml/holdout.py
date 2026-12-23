"""Run only AFTER freezing validation choices, once per final experiment."""

from run import K, sample, validate, score, pd, np, Path, argparse, json, hashlib


def evaluate(run, path):
    metadata = json.loads((run / "metrics.json").read_text(encoding="utf8"))
    if not metadata.get("train_sha256"):
        raise ValueError("Use a real training run with --train first.")
    frozen = run / "next7.csv"
    pred = pd.read_csv(frozen, parse_dates=["dt", "target"])
    n = metadata["pairs"]
    keys = list(pred[K].drop_duplicates().itertuples(index=False, name=None))
    actual, _ = sample(path, n, keys)
    actual = validate(actual, n, 7).rename(
        columns={
            "dt": "target",
            "sale_amount": "actual",
            "stock_hour6_22_cnt": "target_oos",
        }
    )
    test = pred.merge(actual, on=K + ["target"], validate="one_to_one")
    if (
        len(test) != n * 7
        or len(pred) != len(test)
        or pred.dt.nunique() != 1
        or not (test.h == (test.target - test.dt).dt.days).all()
        or test.h.min() != 1
        or test.h.max() != 7
        or not np.isfinite(test[["week", "boosted"]]).all().all()
    ):
        raise ValueError("Check dates, keys and predictions. Expected the next 7 days.")
    with path.open("rb") as f:
        sha = hashlib.file_digest(f, "sha256").hexdigest()
    return {
        "eval_sha256": sha,
        "pred_sha256": hashlib.sha256(frozen.read_bytes()).hexdigest(),
        "metrics": score(test),
        "daily": {str(h): score(g) for h, g in test.groupby("h")},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("eval_file", type=Path)
    args = parser.parse_args()
    out = args.run / "holdout.json"
    if out.exists():
        parser.error("Holdout report already exists. Do not tune on it.")
    result = evaluate(args.run, args.eval_file)
    with out.open("x", encoding="utf8") as f:
        json.dump(result, f, indent=2, allow_nan=False)
    print(json.dumps(result["metrics"], indent=2))
