"""SupplyMind internal service. Start with uvicorn engine:app --app-dir week3."""

import os, json, secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ml"))
import lightgbm as lgb
from global_model import matrix, MODELS
from api import app
from core import pd, np, sha
from fastapi import Request, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ConfigDict
from ortools.sat.python import cp_model
from datetime import date
from typing import Annotated

fit = json.loads((MODELS / "fit.json").read_text())
if sha(MODELS / "global.txt") != fit["model_sha256"]:
    raise RuntimeError("LightGBM digest mismatch")
model = lgb.Booster(model_file=str(MODELS / "global.txt"))


key = os.getenv("ENGINE_KEY", "")
if len(key) < 32:
    raise RuntimeError(
        "Set ENGINE_KEY to a private random value of 32 characters or more."
    )


@app.middleware("http")
async def internal(request: Request, call_next):
    if request.url.path != "/health" and not secrets.compare_digest(
        request.headers.get("X-Engine-Key", "").encode(), key.encode()
    ):
        return JSONResponse({"detail": "Unauthorised"}, status_code=401)
    if request.method == "POST":
        size = request.headers.get("content-length", "")
        if (
            not size.isdecimal()
            or len(size) > 10
            or "transfer-encoding" in request.headers
        ):
            return JSONResponse({"detail": "Content length required"}, status_code=411)
        if int(size) > 3_000_000:
            return JSONResponse({"detail": "Request too large"}, status_code=413)
    return await call_next(request)


class Demand(BaseModel):
    model_config = ConfigDict(extra="forbid")
    history: list[Annotated[float, Field(ge=0, le=10000, allow_inf_nan=False)]] = Field(
        min_length=28, max_length=28
    )
    outages: list[Annotated[int, Field(ge=0, le=16)]] = Field(
        min_length=28, max_length=28
    )
    origin: date


@app.post("/forecast")
def forecast(x: Demand):
    table = matrix(
        np.asarray([x.history], np.float32),
        np.asarray([x.outages], np.float32),
        x.origin,
    )
    contrib = model.predict(table, pred_contrib=True, num_threads=2)
    pred = model.predict(table, num_threads=2)
    np.testing.assert_allclose(pred, contrib.sum(axis=1), atol=1e-6)
    return dict(
        forecast=np.maximum(pred, 0).tolist(),
        shap=contrib.tolist(),
        radius=fit["radius"],
        cutoff=fit["cutoff"],
    )


class Route(BaseModel):
    item: int = Field(ge=1, le=100000)
    surplus: int = Field(ge=0, le=100000)
    fixed: int = Field(ge=0, le=1000000)
    rate: int = Field(ge=0, le=100000)
    arrival: int = Field(ge=1, le=7)


class Plan(BaseModel):
    routes: list[Route] = Field(max_length=12)
    pack: int = Field(ge=1, le=1000)
    demand: list[Annotated[int, Field(ge=0, le=100000)]] = Field(
        min_length=7, max_length=7
    )
    space: int = Field(ge=0, le=1000000)
    penalty: int = Field(ge=1, le=100000)
    budget: int = Field(ge=0, le=10000000)


@app.post("/optimize")
def optimize(x: Plan):
    if len(set(r.item for r in x.routes)) != len(x.routes):
        raise HTTPException(422, "Repeated donor")
    m = cp_model.CpModel()
    amount = []
    cost = []
    for r in x.routes:
        packs = m.new_int_var(0, r.surplus // x.pack, f"p{r.item}")
        active = m.new_bool_var(f"active{r.item}")
        m.add(packs == 0).only_enforce_if(~active)
        m.add(packs >= 1).only_enforce_if(active)
        amount.append(packs * x.pack)
        cost.append(r.fixed * active + r.rate * packs * x.pack)
    m.add(sum(amount) <= x.space)
    m.add(sum(cost) <= x.budget)
    lost = []
    for day, need in enumerate(x.demand, 1):
        unmet = m.new_int_var(0, need, f"loss{day}")
        m.add(
            sum(q for q, r in zip(amount, x.routes) if r.arrival <= day)
            + sum(lost)
            + unmet
            >= sum(x.demand[:day])
        )
        lost.append(unmet)
    m.minimize(sum(cost) + x.penalty * sum(lost) + sum(amount))
    solver = cp_model.CpSolver()
    solver.parameters.num_workers = 1
    solver.parameters.max_time_in_seconds = 2
    s = solver.solve(m)
    if s not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise HTTPException(503, "No feasible plan returned")
    return dict(
        status=solver.status_name(s),
        shipments=[
            dict(item=r.item, qty=solver.value(q), arrival=r.arrival)
            for q, r in zip(amount, x.routes)
            if solver.value(q)
        ],
        cost=sum(solver.value(c) for c in cost),
        unmet=sum(solver.value(l) for l in lost),
    )


from business import router

app.include_router(router)
