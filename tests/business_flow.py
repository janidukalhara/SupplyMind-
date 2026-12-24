"""Integration suite for a dedicated disposable database after legacy tests."""

from integration import call
import base64, os, uuid, io, datetime
from openpyxl import Workbook, load_workbook


def fixture(name="Tea", excel=False):
    rows = [
        "date,warehouse,sku,product,units_sold,on_hand,unit_cost,supplier,lead_days,pack_size,capacity,expiry_days,stockout_hours".split(
            ","
        )
    ]
    for day in range(56):
        for site, stock in [("North", 50), ("South", 240)]:
            rows.append(
                [
                    str(datetime.date(2026, 1, 1) + datetime.timedelta(days=day)),
                    site,
                    "TEA01",
                    name,
                    10 + day % 5 + (day > 48) * 20,
                    stock,
                    175,
                    "Estate",
                    2,
                    5,
                    500,
                    24,
                    0,
                ]
            )
    if excel:
        out = io.BytesIO()
        book = Workbook()
        for line in rows:
            book.active.append(line)
        book.save(out)
        return out.getvalue()
    return ("\n".join(",".join(map(str, r)) for r in rows) + "\n").encode()


def login(name):
    return call(
        "/api/login", body=dict(username=name, password=os.environ["ADMIN_PASSWORD"])
    )["token"]


def state(t):
    return call("/api/state", t)


def cmd(t, op, status=200, **kw):
    return call(
        "/api/command",
        t,
        dict(
            op=op,
            key=str(uuid.uuid4()),
            rev=state(t)["rev"],
            workspace=state(t)["workspace"],
            **kw
        ),
        status,
    )


def activate(t, fresh=False):
    payload = dict(
        filename="data.xlsx" if fresh else "data.csv",
        data=base64.b64encode(fixture("Rice" if fresh else "Tea", fresh)).decode(),
    )
    preview = call("/api/preview", t, payload)
    assert preview["rows"] == 112
    s = state(t)
    payload.update(
        company="Second" if fresh else "First",
        username="company2",
        password=os.environ["ADMIN_PASSWORD"],
        fresh=fresh,
        confirm=True,
        workspace=s["workspace"],
        rev=s["rev"],
        digest=preview["digest"],
    )
    call("/api/activate", t, payload)
    call("/api/activate", t, payload, 400 if not fresh else 409)


def run():
    t = login("admin")
    activate(t)
    s = state(t)
    assert (
        len(s["catalog"]) == 2
        and len(s["lots"]) == 2
        and s["analysis"]["results"][0]["drift"] > 30
    )
    assert (
        s["analysis"]["candidateWape"] is not None
        and len(s["analysis"]["results"][0]["forecast"]) == 7
    )
    assert (
        call("/api/inference", t, {"id": 1})["forecast"]
        == s["analysis"]["results"][0]["forecast"]
    )
    call("/api/preview", t, dict(filename="a.csv", data="YmFk"), 400)
    assert state(t)["workspace"] == s["workspace"]
    call(
        "/api/command",
        t,
        dict(op="train", key=str(uuid.uuid4()), rev=s["rev"], workspace=0),
        409,
    )
    cmd(t, "location", name="Third")
    cmd(t, "location", name="New depot", id=3)
    cmd(t, "vendor", name="Tea Co", contact="buyer@example.org", lead=3)
    item = dict(
        name="New",
        code="Z9",
        site=3,
        supplier=2,
        capacity=24,
        cost=500,
        pack=2,
        initial=0,
    )
    cmd(t, "product", **item)
    cmd(t, "product", **{**item, "name": "Replacement", "id": 3})
    cmd(t, "removeLocation", 400, id=3)
    cmd(t, "removeProduct", id=3)
    cmd(t, "removeLocation", id=3)
    cmd(t, "draft", id=1, qty=5)
    cmd(t, "approve", id=1)
    cmd(t, "send", id=1)
    cmd(t, "receive", id=1, qty=5, expiry=5)
    assert state(t)["performance"][0]["ontime"] == 1
    lines = [dict(item=i, units=4, outage=0) for i in (1, 2)]
    day = "2026-02-26"
    cmd(t, "closeDay", 400, day=day, lines=[lines[0], {**lines[1], "units": 500}])
    assert state(t)["analysis"]["origin"] == "2026-02-25"
    cmd(t, "closeDay", day=day, lines=lines)
    assert state(t)["analysis"]["origin"] == day and state(t)["run"] > s["run"]
    cmd(t, "train")
    for f in ["pdf", "xlsx"]:
        raw = base64.b64decode(call("/api/report", t, dict(format=f))["data"])
        if f == "xlsx":
            assert load_workbook(io.BytesIO(raw)).active["C2"].value == "Tea"
        else:
            assert raw.startswith(b"%PDF")
    activate(t, True)
    b = login("company2")
    assert (
        state(b)["catalog"][0]["name"] == "Rice"
        and state(t)["catalog"][0]["name"] == "Tea"
    )
    assert len(state(b)["users"]) == 1 and state(b)["orders"] == []
    cmd(t, "account", 400, username="company2", role="viewer", active=False)
    cmd(
        b,
        "account",
        username="worker2",
        password=os.environ["ADMIN_PASSWORD"],
        role="viewer",
    )
    v = login("worker2")
    cmd(v, "train", 403)
    call("/api/preview", v, {}, 403)
    cmd(b, "email", recipient="test@example.invalid")
    cmd(b, "train")
    assert state(b)["mail"] and not state(t)["mail"]
    # Establish a known error baseline, then check a change on unseen sales.
    csv = "date,warehouse,sku,product,units_sold,on_hand,unit_cost,supplier,lead_days\n2026-03-01,Hill,C3,Cocoa,0,500,15,Grower,2\n"
    packet = dict(filename="cocoa.csv", data=base64.b64encode(csv.encode()).decode())
    current = state(t)
    packet.update(
        company="First",
        confirmation="First",
        confirm=True,
        workspace=current["workspace"],
        rev=current["rev"],
        digest=call("/api/preview", t, packet)["digest"],
    )
    call("/api/activate", t, packet)
    assert state(t)["orders"] == [] and state(t)["catalog"][0]["name"] == "Cocoa"
    for i in range(1, 29):
        cmd(
            t,
            "closeDay",
            day="2026-03-%02d" % (i + 1),
            lines=[dict(item=1, units=0 if i <= 21 else 15, outage=0)],
        )
    assert state(t)["errorDrift"]["alert"] and state(t)["errorDrift"]["days"] == 28
    assert state(b)["catalog"][0]["name"] == "Rice"
    print(
        "PASS business activation, CSV, XLSX, rollback, isolated companies, permissions, sales, catalogue, receipts, training, notifications and exports"
    )


if __name__ == "__main__":
    run()
