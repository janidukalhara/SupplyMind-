"""Local API. From project root run python -m uvicorn api:app --app-dir week3."""

from core import (
    HERE,
    ROOT,
    F,
    Path,
    sha,
    np,
    pd,
    xgb,
    load_model,
    adjust,
    features,
    explain,
)
from datetime import date as CalendarDate
from typing import Annotated, Literal
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator
import os, json


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid")
    date: CalendarDate
    sales: list[Annotated[float, Field(ge=0, le=1e6, allow_inf_nan=False)]] = Field(
        min_length=24, max_length=24
    )
    stockout: list[Annotated[int, Field(ge=0, le=1, strict=True)]] = Field(
        min_length=24, max_length=24
    )


class History(BaseModel):
    model_config = ConfigDict(extra="forbid")
    store_id: int = Field(ge=0)
    product_id: int = Field(ge=0)
    history: list[Record] = Field(min_length=28, max_length=90)

    @model_validator(mode="after")
    def ordered(self):
        dates = [r.date for r in self.history]
        if (
            dates[0].year < 1900
            or dates[-1].year > 2200
            or any((b - a).days != 1 for a, b in zip(dates, dates[1:]))
        ):
            raise ValueError(
                "Use consecutive dates in increasing order between 1900 and 2200."
            )
        return self


def build_frame(payload):
    return pd.DataFrame(
        [
            dict(
                store_id=payload.store_id,
                product_id=payload.product_id,
                dt=pd.Timestamp(r.date),
                sale_amount=float(sum(r.sales)),
                hours_sale=r.sales,
                hours_stock_status=r.stockout,
                stock_hour6_22_cnt=sum(r.stockout[6:22]),
            )
            for r in payload.history
        ]
    )


def resources(folder):
    spec, new = load_model(folder)
    source = ROOT / "week2/results"
    oldspec = json.loads((source / "selection.json").read_text())
    if sha(source / "selected.ubj") != oldspec["refit"]["sha256"]:
        raise ValueError("Week 2 model digest mismatch")
    old = xgb.Booster(params={"nthread": 2})
    old.load_model(source / "selected.ubj")
    if old.feature_names != F:
        raise ValueError("Unexpected Week 2 feature set")
    return spec, {"week2": old, "week3": new}


@asynccontextmanager
async def lifespan(app):
    folder = Path(os.getenv("SUPPLYMIND_RUN", str(HERE / "reference")))
    app.state.spec, app.state.models = resources(folder)
    app.state.example = json.loads((folder / "request.json").read_text())
    yield


app = FastAPI(
    title="SupplyMind AI",
    description="Seven-day forecasts of normalised retail sales. Local research demo.",
    version="0.3.0",
    lifespan=lifespan,
)


@app.get("/health")
def health(request: Request):
    return {
        "status": "ready",
        "default": "week2",
        "challenger": request.app.state.spec["winner"],
        "training_cutoff": request.app.state.spec["cutoff"],
    }


@app.get("/example", response_model=History)
def example(request: Request):
    return request.app.state.example


@app.post("/predict")
def forecast(
    payload: History, request: Request, model: Literal["week2", "week3"] = "week2"
):
    spec = request.app.state.spec
    booster = request.app.state.models[model]
    d = build_frame(payload)
    z = features(adjust(d, spec["method"]))
    future = z[z.dt == d.dt.max()].sort_values("h")
    cols = booster.feature_names
    margins, values = explain(booster, future, cols)
    pts = []
    for i, row in enumerate(future.itertuples()):
        y = max(0, float(margins[i]))
        pt = dict(
            date=str(row.target.date()),
            h=int(row.h),
            forecast=y,
            raw_margin=float(margins[i]),
            base=float(values[i, -1]),
            shap={f: float(v) for f, v in zip(cols, values[i, :-1])},
        )
        if model == "week3":
            rad = spec["band_radius"][str(row.h)]
            pt["empirical_band80"] = [max(0, y - rad), y + rad]
        pts.append(pt)
    return dict(
        store_id=payload.store_id,
        product_id=payload.product_id,
        model=model,
        unit="normalised observed sales",
        origin=str(d.dt.max().date()),
        days=pts,
    )
