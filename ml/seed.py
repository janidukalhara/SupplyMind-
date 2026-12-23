"""Generate the same labelled scenario for the frontend, API and offline playback."""

from global_model import *
from pathlib import Path
import math


def generate():
    root = MODELS.parent
    model = lgb.Booster(model_file=str(MODELS / "global.txt"))
    run = json.loads((MODELS / "fit.json").read_text())
    keys = np.load(DATA / "locked.npz")["keys"]
    products = sorted(
        set.intersection(*[set(keys[keys[:, 0] == i, 1]) for i in range(3)])
    )[:12]
    df = pd.read_parquet(
        DATA / "train.parquet",
        filters=[("store_id", "in", [0, 1, 2]), ("product_id", "in", products)],
        columns=["store_id", "product_id", "dt", "sale_amount", "stock_hour6_22_cnt"],
    ).sort_values(["store_id", "product_id", "dt"])
    names = [
        "Hass avocado",
        "Fresh milk",
        "Blueberries",
        "Vine tomatoes",
        "Organic eggs",
        "Greek yogurt",
        "Cavendish bananas",
        "Baby spinach",
        "Strawberries",
        "Sourdough loaf",
        "Baby carrots",
        "Valencia oranges",
    ]
    suppliers = [
        dict(
            id=i + 1,
            name=n,
            lead=lead,
            contact=f"orders@{n.lower().split()[0]}.example",
        )
        for i, (n, lead) in enumerate(
            [
                ("Highland Harvest", 3),
                ("Meadow Dairy", 2),
                ("Greenline Foods", 2),
                ("Orchard Direct", 4),
            ]
        )
    ]
    items = []
    for (site, prod), a in df.groupby(["store_id", "product_id"]):
        i = products.index(prod)
        y = a.sale_amount.to_numpy(dtype="float32")[-28:]
        o = a.stock_hour6_22_cnt.to_numpy(dtype="float32")[-28:]
        m = matrix(y[None], o[None], run["cutoff"])
        f = np.maximum(model.predict(m, num_threads=2), 0)
        sh = model.predict(m, num_threads=2, pred_contrib=True)
        np.testing.assert_allclose(sh.sum(1), model.predict(m, num_threads=2))
        scale = 40
        units = np.rint(f * scale).astype(int)
        ratio = [0.13, 0.34, 0.89, 0.05, 0.68, 0.84, 1.38, 1.2, 0.67, 1.15, 0.82, 1.3][
            (i + site * 4) % 12
        ]
        qty = max(3, int(units.sum() * ratio))
        if (i + site * 4) % 12 == 3:
            qty = 0
        lots = [dict(qty=qty, expiry=12)] if qty else []
        if i in (4, 9) and qty > 2:
            lots = [dict(qty=qty // 2, expiry=2), dict(qty=qty - qty // 2, expiry=8)]
        items.append(
            dict(
                id=len(items) + 1,
                sku=i + 1,
                site=int(site) + 1,
                sourceStore=int(site),
                sourceProduct=int(prod),
                name=names[i],
                supplier=[1, 2, 4, 1, 3, 2, 4, 3, 4, 3, 1, 4][i],
                cost=[330, 450, 750, 110, 460, 320, 70, 185, 650, 490, 130, 210][i],
                pack=[6, 12, 8, 10][i % 4],
                capacity=max(600, qty * 3, int(units.sum() * 2)),
                lots=lots,
                scale=scale,
                history=y.astype(float).round(4).tolist(),
                outages=o.astype(int).tolist(),
                forecast=f.round(6).tolist(),
                shap=sh.round(6).tolist(),
            )
        )
    data = dict(
        items=items,
        suppliers=suppliers,
        columns=model.feature_name() + ["base"],
        fit=run,
        evaluation=json.loads((MODELS / "evaluation.json").read_text()),
    )
    for name in ["web/seed.json", "api/src/main/resources/seed.json"]:
        (root / name).write_text(json.dumps(data, separators=(",", ":")))


if __name__ == "__main__":
    generate()
