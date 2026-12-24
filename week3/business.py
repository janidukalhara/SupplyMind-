"""Internal business data services. Requests are assembled by the authenticated ledger."""

import base64, csv, io, zipfile, os, json, math, re, smtplib, ssl, threading
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from collections import defaultdict
from fastapi import APIRouter, HTTPException
from openpyxl import load_workbook, Workbook
from openpyxl.utils import get_column_letter
from reportlab.pdfgen.canvas import Canvas
import numpy as np
import lightgbm as lgb

router = APIRouter()
lock = threading.Lock()
FIELDS = "date,warehouse,sku,product,units_sold,on_hand,unit_cost,supplier,lead_days,pack_size,capacity,expiry_days,stockout_hours".split(
    ","
)


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def rows(payload):
    raw = base64.b64decode(payload["data"], validate=True)
    require(0 < len(raw) <= 2 * 1024 * 1024, "Maximum file size is 2 MiB.")
    ext = payload["filename"].lower().split(".")[-1]
    if ext == "csv":
        yield from csv.reader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
        return
    require(ext == "xlsx", "Use a UTF-8 CSV or XLSX workbook.")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        require(
            len(archive.infolist()) <= 150
            and sum(f.file_size for f in archive.infolist()) < 16000000,
            "Workbook expands beyond limits.",
        )
        require(
            not any(
                "vbaproject" in f.lower() or "externallinks" in f.lower()
                for f in archive.namelist()
            ),
            "Macros and linked workbooks are unsupported.",
        )
    wb = load_workbook(
        io.BytesIO(raw), read_only=True, keep_links=False, data_only=False
    )
    try:
        require(len(wb.worksheets) == 1, "Use one worksheet per file.")
        ws = wb.worksheets[0]
        require(
            (ws.max_row or 0) <= 10001 and (ws.max_column or 0) <= 20,
            "Worksheet too large.",
        )
        ws.reset_dimensions()
        for row in ws.iter_rows():
            require(
                not any(c.data_type in ("f", "e") for c in row),
                "Remove formulas and Excel errors. Paste plain values.",
            )
            yield [c.value for c in row]
    finally:
        wb.close()


def parse(p):
    it = iter(rows(p))
    keys = [str(k or "").strip().lower() for k in next(it, [])]
    require(
        len(set(keys)) == len(keys)
        and set(FIELDS[:9]) <= set(keys)
        and set(keys) <= set(FIELDS),
        "Use the template headers. Required fields are " + ", ".join(FIELDS[:9]),
    )
    groups = defaultdict(dict)
    names = {}
    suppliers = {}
    sites = {}
    products = {}
    for i, row in enumerate(it, 2):
        require(i <= 10001, "Limit is 10,000 daily rows.")
        if all(x is None or x == "" for x in row):
            continue
        require(len(row) <= len(keys), f"Row {i} has extra columns.")
        r = dict(zip(keys, row))

        def field(k, default=""):
            val = r.get(k)
            if val is None or val == "":
                val = default
            v = str(val).strip()
            require(
                0 < len(v) <= 64
                and v[0] not in "=+-@"
                and all(c.isprintable() for c in v),
                f"Row {i} has an invalid {k}.",
            )
            return v

        def number(k, lo, hi, default=""):
            a = field(k, default)
            require(
                re.fullmatch(r"[0-9]+(?:\.0+)?", a) and lo <= int(float(a)) <= hi,
                f"Row {i} needs whole {k} between {lo} and {hi}.",
            )
            return int(float(a))

        raw = r.get("date")
        try:
            d = (
                raw.date()
                if isinstance(raw, datetime)
                else date.fromisoformat(field("date"))
            )
        except Exception:
            raise ValueError(f"Row {i} needs a date in YYYY-MM-DD format.")
        require(2000 <= d.year <= 2099, f"Row {i} date out of range.")
        site, sku, name, supplier = map(
            field, ["warehouse", "sku", "product", "supplier"]
        )
        lead = number("lead_days", 1, 6)
        require(
            names.setdefault(sku, name) == name
            and suppliers.setdefault(supplier, lead) == lead,
            f"Row {i} has conflicting product or supplier details.",
        )
        k = (site, sku)
        require(d not in groups[k], f"Row {i} duplicates a warehouse, SKU and date.")
        cap = number("capacity", 1, 100000, 100000)
        groups[k][d] = dict(
            units=number("units_sold", 0, 50000),
            out=number("stockout_hours", 0, 16, 0),
            qty=number("on_hand", 0, cap),
            cost=number("unit_cost", 1, 100000),
            capacity=cap,
            pack=number("pack_size", 1, min(1000, cap), 1),
            expiry=number("expiry_days", 1, 365, 365),
            supplier=supplier,
        )
        sites.setdefault(site, len(sites) + 1)
        products.setdefault(sku, len(products) + 1)
    require(
        groups and len(groups) <= 100 and len(sites) <= 12,
        "Provide 1–100 warehouse/SKU pairs across at most 12 warehouses.",
    )
    end = max(max(v) for v in groups.values())
    vendors = {k: i for i, k in enumerate(suppliers, 1)}
    items = []
    for (site, sku), g in groups.items():
        dates = sorted(g)
        require(
            dates[-1] == end and len(g) == (end - dates[0]).days + 1,
            f"Check {site} / {sku}. Each history must be consecutive and end on {end}. Include explicit zero-sales days.",
        )
        b = g[end]
        items.append(
            dict(
                site=sites[site],
                sku=products[sku],
                code=sku,
                name=names[sku],
                supplier=vendors[b["supplier"]],
                qty=b["qty"],
                pack=b["pack"],
                cost=b["cost"],
                capacity=b["capacity"],
                expiry=b["expiry"],
                sales=[g[d]["units"] for d in dates],
                outages=[g[d]["out"] for d in dates],
            )
        )
    return dict(
        origin=str(end),
        rows=sum(map(len, groups.values())),
        sites=list(sites),
        suppliers=[dict(name=k, lead=v) for k, v in suppliers.items()],
        items=items,
    )


@router.post("/business/parse")
def upload(p: dict):
    try:
        return parse(p)
    except ValueError as e:
        raise HTTPException(422, str(e)[:240])
    except Exception:
        raise HTTPException(
            422, "Unreadable spreadsheet. Use the CSV or XLSX template."
        )


COLS = ["last_sale", "last_week", "mean_7", "mean_28", "outage_7", "weekday", "horizon"]


def features(y, o, origin):
    avg = sum(y[-7:]) / max(1, min(len(y), 7))
    return [
        [
            y[-1] if y else 0,
            y[h - 7] if len(y) >= 7 else avg,
            avg,
            sum(y[-28:]) / max(1, min(len(y), 28)),
            sum(o[-7:]) / max(1, min(len(o), 7)),
            (origin.weekday() + h + 1) % 7,
            h + 1,
        ]
        for h in range(7)
    ]


def train(items, cutoff, hold):
    rows = []
    labels = []
    for b in items:
        y, o = b["sales"], b["outages"]
        for t in range(len(y) - hold - 7, max(6, len(y) - 371), -7):
            rows.extend(features(y[:t], o[:t], cutoff - timedelta(days=len(y) - t)))
            labels.extend(y[t : t + 7])
    if len(labels) < 14:
        return None
    return lgb.train(
        dict(
            objective="regression_l1",
            verbosity=-1,
            num_threads=1,
            seed=42,
            learning_rate=0.08,
            num_leaves=12,
            min_data_in_leaf=max(2, min(12, len(labels) // 20)),
            min_data_in_bin=1,
            force_col_wise=True,
        ),
        lgb.Dataset(np.asarray(rows, dtype=float), label=labels, feature_name=COLS),
        num_boost_round=60,
    )


def predict(b, origin, model):
    y, o = b["sales"], b["outages"]
    x = np.asarray(features(y, o, origin), dtype=float)
    if len(y) < 7 or model is None:
        pred = x[:, 1]
        contrib = np.zeros((7, 8))
        contrib[:, 1 if len(y) >= 7 else 2] = pred
        method = (
            "Seasonal naive"
            if len(y) >= 7
            else "Short history mean" if y else "Awaiting sales"
        )
    else:
        contrib = model.predict(x, pred_contrib=True, num_threads=1)
        pred = np.maximum(0, contrib.sum(1))
        method = "Company LightGBM"
    previous = sum(y[-28:-7]) / 21
    current = sum(y[-7:]) / 7
    drift = (
        None if len(y) < 28 else round(100 * (current - previous) / max(1, previous), 1)
    )
    return dict(
        id=b["id"],
        forecast=pred.round(6).tolist(),
        shap=contrib.round(6).tolist(),
        method=method,
        drift=drift,
        observations=len(y),
    )


def fit(p):
    items = p["items"]
    origin = date.fromisoformat(p["origin"])
    # Each fold is cut before the held-out labels for every series.
    candidate = train(items, origin, 7)
    errors = []
    base = []
    actual = []
    for b in items:
        if len(b["sales"]) < 14:
            continue
        y, o = b["sales"], b["outages"]
        x = np.asarray(
            features(y[:-7], o[:-7], origin - timedelta(days=7)), dtype=float
        )
        baseline = x[:, 1]
        target = np.asarray(y[-7:])
        base.append(abs(target - baseline))
        actual.extend(target.tolist())
        if candidate is not None:
            errors.append(
                abs(target - np.maximum(0, candidate.predict(x, num_threads=1)))
            )
    use = bool(errors) and np.mean(errors) < np.mean(base)
    fitted = train(items, origin, 0)
    # Keep the candidate artifact even if validation favours the transparent baseline.
    model = fitted if use else None

    def wape(a):
        return (
            round(float(100 * np.sum(a) / sum(actual)), 3)
            if a and sum(actual) > 0
            else None
        )

    radius = (
        np.quantile(errors if use else base, 0.8, axis=0, method="higher").tolist()
        if base
        else None
    )
    return dict(
        model=fitted.model_to_string() if fitted else "",
        chosen="Company LightGBM" if use else "Seasonal naive",
        origin=p["origin"],
        validationN=len(actual),
        baselineWape=wape(base),
        candidateWape=wape(errors),
        radius=radius,
        columns=COLS,
        results=[predict(b, origin, model) for b in items],
    )


@router.post("/business/fit")
def run_fit(p: dict):
    with lock:
        return fit(p)


@router.post("/business/infer")
def run_infer(p: dict):
    with lock:
        model = lgb.Booster(model_str=p["model"]) if p["model"] else None
        return predict(p["item"], date.fromisoformat(p["origin"]), model)


def literal(val):
    if isinstance(val, str) and val.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + val
    return val


@router.post("/business/report")
def report(p: dict):
    out = io.BytesIO()
    if p["format"] == "xlsx":
        wb = Workbook()
        wb.remove(wb.active)
        for key, rows_ in p["tables"].items():
            ws = wb.create_sheet(key)
            ws.freeze_panes = "A2"
            for row in rows_:
                ws.append([literal(v) for v in row])
            for col in range(1, len(rows_[0]) + 1):
                ws.column_dimensions[get_column_letter(col)].width = 22
        wb.save(out)
    else:
        doc = Canvas(out, pagesize=(850, 600))
        for title, table in p["tables"].items():
            for start in range(1, max(2, len(table)), 27):
                doc.setFillColorRGB(0.12, 0.19, 0.42)
                doc.setFont("Helvetica-Bold", 16)
                doc.drawString(24, 563, p["title"][:76])
                doc.setFont("Helvetica-Bold", 11)
                doc.drawString(24, 541, title)
                for j, row in enumerate([table[0]] + table[start : start + 27]):
                    doc.setFont("Helvetica-Bold" if j == 0 else "Helvetica", 9)
                    width = 800 / len(row)
                    for k, v in enumerate(row):
                        doc.drawString(
                            24 + k * width, 515 - j * 18, str(v)[: int(width / 6)]
                        )
                doc.showPage()
        doc.save()
    return {"data": base64.b64encode(out.getvalue()).decode()}


@router.post("/business/notify")
def send(p: dict):
    if not os.getenv("SMTP_HOST") or not os.getenv("SMTP_FROM"):
        return {"status": "Not configured"}
    msg = EmailMessage()
    msg["Subject"] = "SupplyMind inventory alerts"
    msg["From"] = os.environ["SMTP_FROM"]
    msg["To"] = p["recipient"]
    msg.set_content(p["body"])
    try:
        with smtplib.SMTP(
            os.environ["SMTP_HOST"], int(os.getenv("SMTP_PORT", "587")), timeout=8
        ) as server:
            if os.environ["SMTP_HOST"] not in ("127.0.0.1", "localhost"):
                server.starttls(context=ssl.create_default_context())
            if os.getenv("SMTP_USER"):
                server.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
            server.send_message(msg)
        return {"status": "Sent"}
    except Exception:
        return {"status": "Failed"}
