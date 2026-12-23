"""Import immutable results into local MLflow. Training can run separately on low RAM."""

import argparse, hashlib, json, os
from pathlib import Path

os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")
import mlflow
from mlflow import MlflowClient
import pandas as pd

HERE = Path(__file__).resolve().parent


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def track(folder):
    freeze = folder / "freeze.json"
    sig = digest(freeze)
    spec = json.loads(freeze.read_text())
    for name, val in spec["files"].items():
        if digest(folder / name) != val:
            raise ValueError("Changed file: " + name)
    db = HERE / "tracking"
    db.mkdir(exist_ok=True)
    uri = "sqlite:///" + (db / "mlflow.db").as_posix()
    mlflow.set_tracking_uri(uri)
    print("Tracking:", uri, flush=True)
    client = MlflowClient()
    name = "SupplyMind-Week3"
    ex = client.get_experiment_by_name(name)
    eid = (
        ex.experiment_id
        if ex
        else client.create_experiment(
            name, artifact_location=(db / "artifacts").as_uri()
        )
    )
    records = pd.read_csv(folder / "trials.csv")
    folds = pd.read_csv(folder / "folds.csv")

    def seen(tag):
        return bool(
            client.search_runs(
                [eid],
                f"tags.bundle = '{sig}' AND tags.stage = '{tag}' AND attributes.status = 'FINISHED'",
            )
        )

    for _, row in records.iterrows():
        trial = row.trial
        if seen(trial):
            continue
        with mlflow.start_run(
            experiment_id=eid,
            run_name=trial,
            tags={"bundle": sig, "stage": trial, "type": "validation"},
        ):
            mlflow.log_params({k: row[k] for k in ["mode", "depth", "eta", "rounds"]})
            mlflow.log_params(
                {
                    "seed": spec["seed"],
                    "method": spec["method"] if row["mode"] == "recovered" else "none",
                    "validation_rows": int(row.n),
                    "training_cutoff": spec["cutoff"],
                    "objective": spec["objective"],
                }
            )
            mlflow.log_metrics(
                {
                    k: float(row[k])
                    for k in ["mae", "rmse", "bias", "wape_pct", "available_wape"]
                }
            )
            for r in folds[folds.trial == trial].itertuples():
                mlflow.log_metric("fold_wape", r.wape_pct, step=int(r.fold))
            if trial == spec["winner"]:
                mlflow.set_tag("selected_on_validation", "yes")
                for file in [
                    "model.ubj",
                    "freeze.json",
                    "shap_global.csv",
                    "mask_scores.csv",
                    "trials.csv",
                    "folds.csv",
                ]:
                    mlflow.log_artifact(str(folder / file))
    if (folder / "final").is_dir() and not seen("final"):
        final = folder / "final"
        summary = json.loads((final / "summary.json").read_text())
        if summary["frozen_sha256"] != sig:
            raise ValueError("Holdout belongs to another experiment")
        table = pd.read_csv(final / "scores.csv")
        with mlflow.start_run(
            experiment_id=eid,
            run_name="final-evaluation",
            tags={"bundle": sig, "stage": "final", "type": "holdout"},
        ):
            mlflow.log_param("locked_candidate", spec["winner"])
            for r in table[table.segment == "all"].itertuples():
                mlflow.log_metrics(
                    {
                        r.model + "_" + k: getattr(r, k)
                        for k in ["mae", "rmse", "bias", "wape_pct"]
                    }
                )
            mlflow.log_metric("coverage80", summary["coverage80"])
            for f in ["scores.csv", "summary.json"]:
                mlflow.log_artifact(str(final / f))
    models = HERE.parent / "models"
    if (models / "evaluation.json").exists():
        fit = json.loads((models / "fit.json").read_text())
        result = json.loads((models / "evaluation.json").read_text())
        if digest(models / "global.txt") != fit["model_sha256"]:
            raise ValueError("Changed global model")
        tag = "global-" + fit["model_sha256"]
        if not seen(tag):
            with mlflow.start_run(
                experiment_id=eid,
                run_name="global-lightgbm",
                tags={"bundle": sig, "stage": tag, "type": "full-cohort"},
            ):
                mlflow.log_params(
                    {
                        **fit["params"],
                        "training_examples": fit["fit_rows"],
                        "cutoff": fit["cutoff"],
                    }
                )
                for group in ("p", "baseline"):
                    mlflow.log_metrics(
                        {group + "_" + k: v for k, v in result["all"][group].items()}
                    )
                mlflow.log_metric("coverage80", result["coverage"])
                for filename in ("global.txt", "fit.json", "evaluation.json"):
                    mlflow.log_artifact(str(models / filename))
    print(
        "Completed MLflow runs in this bundle:",
        len(
            client.search_runs(
                [eid], f"tags.bundle = '{sig}' AND attributes.status = 'FINISHED'"
            )
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", type=Path, default=HERE / "reference")
    track(p.parse_args().run.resolve())
