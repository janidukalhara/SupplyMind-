"""Score frozen Week 3 predictions on the official next seven days."""

from core import Path, ROOT, pd, np, K, verified, sha, score, dump
from download import HASHES
from run import sample, validate
import argparse, tempfile


def evaluate(folder, source):
    spec = verified(folder)
    p = pd.read_csv(
        folder / "locked_predictions.csv",
        parse_dates=["dt", "target"],
        float_precision="round_trip",
    )
    if (
        len(p) != 700
        or p.dt.nunique() != 1
        or str(p.dt.iloc[0].date()) != spec["cutoff"]
        or p.duplicated(K + ["target"]).any()
        or not p.h.between(1, 7).all()
        or not (p.target - p.dt).dt.days.eq(p.h).all()
    ):
        raise ValueError("Invalid frozen keys or dates.")
    keys = list(p[K].drop_duplicates().itertuples(index=False, name=None))
    if len(keys) != 100:
        raise ValueError("Expected 100 pairs.")
    digest = sha(source)
    if digest != HASHES["eval.parquet"]:
        raise ValueError("Wrong official evaluation file")
    truth, _ = sample(source, 100, keys)
    truth = validate(truth, 100, days=7).rename(
        columns={"dt": "target", "sale_amount": "actual"}
    )
    df = p.merge(truth, on=K + ["target"], how="inner", validate="one_to_one")
    if len(df) != 700:
        raise ValueError("Expected 700 one-to-one matches")
    df["availability"] = np.where(
        df.stock_hour6_22_cnt.eq(0), "no_recorded_stockout", "stockout"
    )
    df["covered"] = df.actual.between(df.low80, df.high80)
    rows = []
    models = ["week", "week2", "selected"] + (
        ["best_recovered"] if "best_recovered" in p else []
    )
    for label, part in [("all", df), *df.groupby("availability"), *df.groupby("h")]:
        for name in models:
            rows.append(
                dict(segment=str(label), model=name, **score(part.actual, part[name]))
            )
    board = pd.DataFrame(rows)
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        result = Path(tmp) / "final"
        result.mkdir()
        board.to_csv(result / "scores.csv", index=False)
        df.to_csv(result / "scored_rows.csv", index=False)
        summary = dict(
            frozen_sha256=sha(folder / "freeze.json"),
            eval_sha256=digest,
            first=str(df.target.min().date()),
            last=str(df.target.max().date()),
            chosen=spec["winner"],
            n=len(df),
            coverage80=float(df.covered.mean()),
            mean_width=float((df.high80 - df.low80).mean()),
        )
        dump(result / "summary.json", summary)
        result.rename(folder / "final")
    print(board.iloc[: len(models) * 3].to_string(index=False))
    print("Actual coverage of nominal 80% bands:", summary["coverage80"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", type=Path, default=ROOT / "ml/runs/week3-01")
    p.add_argument("--eval", type=Path, default=ROOT / "ml/data/eval.parquet")
    a = p.parse_args()
    if (a.run / "final").exists():
        p.error("Already scored. Read final/scores.csv. Never tune on this week.")
    if not a.eval.exists():
        p.error("Run ml/download.py first.")
    evaluate(a.run, a.eval)
