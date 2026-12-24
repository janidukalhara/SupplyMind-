"""Destructive acceptance suite. Use a disposable local database only."""

import json, os, uuid
from urllib.request import build_opener, ProxyHandler, Request
from urllib.error import HTTPError
from pathlib import Path
from time import sleep

http = build_opener(ProxyHandler({}))
base = "http://127.0.0.1:" + os.environ.get("API_PORT", "18080")


def call(path, token="", body=None, expect=200):
    req = Request(
        base + path,
        headers={
            "Content-Type": "application/json",
            **({"Authorization": "Bearer " + token} if token else {}),
        },
        data=json.dumps(body).encode() if body is not None else None,
    )
    try:
        with http.open(req, timeout=30) as r:
            assert r.status == expect, (path, r.status, expect)
            return json.load(r)
    except HTTPError as e:
        assert e.code == expect, (path, e.code, expect, e.read()[:200])


def run():
    for i in range(90):
        try:
            if call("/health")["ready"]:
                break
        except Exception:
            pass
        sleep(1)
    else:
        raise RuntimeError("Backend not ready")
    call("/api/state", expect=401)
    pw = os.environ["ADMIN_PASSWORD"]

    def login(name):
        return call("/api/login", body=dict(username=name, password=pw))["token"]

    t = login("admin")

    def state():
        return call("/api/state", t)

    def quantity(i):
        return sum(x["qty"] for x in state()["lots"] if x["item"] == i)

    def command(op, token=t, expect=200, **kw):
        c = dict(op=op, rev=state()["rev"], key=str(uuid.uuid4()), **kw)
        call("/api/command", token, c, expect)
        return c

    command("account", username="audit-test", password=pw, role="viewer")
    v = login("audit-test")
    assert "users" not in call("/api/state", v)
    command("adjust", token=v, expect=403, id=1, qty=1, out=True, reason="restricted")
    command("account", username="audit-test", active=False, role="viewer")
    call("/api/state", v, expect=401)
    q = quantity(1)
    command("adjust", expect=400, id=1, qty=q + 1, out=True, reason="overdraw")
    assert quantity(1) == q
    draft = command("draft", id=1, qty=12)
    order = state()["orders"][0]["id"]
    call("/api/command", t, {**draft, "key": str(uuid.uuid4())}, 409)
    command("send", id=order, expect=409)
    command("approve", id=order)
    command("send", id=order)
    receive = command("receive", id=order, qty=3, expiry=4)
    assert call("/api/command", t, receive)["duplicate"]
    assert quantity(1) == q + 3 and state()["orders"][0]["status"] == "Partial"
    command("receive", id=order, qty=9, expiry=10)
    assert quantity(1) == q + 12 and state()["orders"][0]["status"] == "Closed"
    before = quantity(13)
    command("transfer", id=1, destination=13, qty=3)
    shipment = state()["transfers"][0]
    assert shipment["expiry"] == 4 and quantity(1) == q + 9
    command("arrive", id=shipment["id"])
    command("arrive", id=shipment["id"], expect=400)
    assert quantity(13) == before + 3
    command("supplier", id=1, name="Test Grower", contact="test@example.org", lead=3)
    command("ack", code="example-risk")
    command(
        "scenario",
        name="Disruption",
        inputs=dict(shock=25, fuel=10, delay=2, closed=0, buffer=10, budget=50000),
    )
    print(
        "Authentication, roles, revocation, concurrency, receipts, transfers, suppliers, alerts and scenarios passed"
    )
    b = json.loads((Path(__file__).resolve().parents[1] / "web/seed.json").read_text())[
        "items"
    ][0]
    payload = dict(origin="2024-06-25", history=b["history"], outages=b["outages"])
    forecast = call("/api/engine/forecast", t, payload)
    assert len(forecast["forecast"]) == 7 and all(
        abs(a - z) < 1e-5 for a, z in zip(forecast["forecast"], b["forecast"])
    )
    assert all(
        abs(max(0, sum(row)) - pred) < 1e-5
        for row, pred in zip(forecast["shap"], forecast["forecast"])
    )
    body = dict(
        routes=[dict(item=13, surplus=20, arrival=2, fixed=10, rate=1)],
        pack=6,
        space=24,
        penalty=200,
        budget=24,
        demand=[3, 20, 0, 0, 0, 0, 0],
    )
    plan = call("/api/engine/optimize", t, body)
    assert (
        plan["cost"] == 22 and plan["unmet"] == 11 and plan["shipments"][0]["qty"] == 12
    ), plan
    assert call("/api/engine/optimize", t, {**body, "budget": 0})["shipments"] == []
    call("/api/logout", t, {})
    call("/api/state", t, expect=401)
    print("LightGBM, contributions, optimisation constraints and logout passed")


if __name__ == "__main__":
    run()
