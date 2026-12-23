"""Check a completed Week 2 run using its predictions and saved model."""

import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd
from train import ROOT, FEATURES, NAMES, K, lgb, xgb, sha, predict, select, scores


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def verify(path):
    info = json.loads((path / "selection.json").read_text(encoding="utf8"))
    require(
        info["features"] == FEATURES and "actual" not in FEATURES, "Unexpected features"
    )
    data = pd.read_csv(path / "predictions.csv", float_precision="round_trip")
    require(
        len(data) == 21 * info["pairs"] and not data.duplicated(K + ["target"]).any(),
        "Bad validation keys",
    )
    require(
        data.groupby("fold").size().to_dict()
        == {i: 7 * info["pairs"] for i in (69, 76, 83)},
        "Bad fold sizes",
    )
    require(
        (
            (pd.to_datetime(data.target) - pd.to_datetime(data.dt)).dt.days == data.h
        ).all(),
        "Invalid target dates",
    )
    require(
        scores([0, 0], [1, 0])["wape_pct"] is None, "Undefined WAPE should stay empty"
    )
    board = pd.read_csv(path / "leaderboard.csv", float_precision="round_trip")
    for name in NAMES:
        sub = board.loc[board.model.eq(name)].iloc[0]
        diff = data[name] - data.actual
        actuals = [
            diff.abs().mean(),
            (diff.pow(2).mean()) ** 0.5,
            100 * diff.abs().sum() / data.actual.sum(),
            diff.mean(),
        ]
        np.testing.assert_allclose(
            actuals, [sub.mae, sub.rmse, sub.wape_pct, sub.bias], rtol=1e-9, atol=1e-9
        )
    winner = info["selected"]
    require(select(board) == winner, "Stored winner disagrees with leaderboard")
    print("PASS - forecast keys, dates, all four metrics and selection")
    source = path / info["refit"]["filename"]
    require(sha(source) == info["refit"]["sha256"], "Model digest mismatch")
    inputs = pd.read_csv(path / "next7_inputs.csv", float_precision="round_trip")
    saved = pd.read_csv(path / "next7.csv", float_precision="round_trip")
    require(
        len(saved) == info["pairs"] * 7 and saved.model.eq(winner).all(),
        "Wrong forecast file",
    )
    require(
        inputs[K + ["dt", "target", "h"]].equals(saved[K + ["dt", "target", "h"]]),
        "Unaligned rows",
    )
    require(
        saved.dt.eq(info["refit"]["cutoff"]).all() and saved.target.gt(saved.dt).all(),
        "Bad forecast cutoff",
    )
    if winner == NAMES[1]:
        model = lgb.Booster(model_file=str(source))
    elif winner == NAMES[2]:
        model = xgb.Booster(params={"nthread": 2})
        model.load_model(source)
    else:
        model = None
    np.testing.assert_allclose(
        predict(winner, model, inputs), saved.forecast, atol=1e-7, rtol=1e-6
    )
    print("PASS - model checksum, reload and", len(saved), "forecasts")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, nargs="?", default=ROOT / "ml/runs/week2-01")
    verify(p.parse_args().folder)
