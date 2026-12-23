import unittest, json
from core import (
    HERE,
    ROOT,
    pd,
    np,
    estimates,
    adjust,
    features,
    verified,
    score,
    F,
    EXTRA,
)
from api import app, History, build_frame
from fastapi.testclient import TestClient


class Week3(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = HERE / "reference"
        cls.spec = verified(cls.directory)
        cls.payload = json.loads((cls.directory / "request.json").read_text())
        cls.d = build_frame(History.model_validate(cls.payload))
        cls.client = TestClient(app)
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)

    def test_no_future_leakage(self):
        x = self.d.copy()
        before = features(adjust(x, "mean"))
        for i in x.index[69:]:
            x.at[i, "hours_sale"] = [100.0] * 24
            x.at[i, "sale_amount"] = 2400.0
        after = features(adjust(x, "mean"))
        c = x.dt.iloc[68]
        pd.testing.assert_frame_equal(
            before.loc[before.dt <= c, F + EXTRA], after.loc[after.dt <= c, F + EXTRA]
        )

    def test_hidden_block_is_unseen(self):
        a = self.d.copy()
        y = estimates(a)[2]
        a.at[60, "hours_sale"] = [1e3] * 24
        z = estimates(a)[2]
        for name in y:
            np.testing.assert_allclose(y[name][60], z[name][60], equal_nan=True)

    def test_recovery_bounds(self):
        d = adjust(self.d, "mean")
        self.assertTrue((d.adjusted >= d.sale_amount).all())
        self.assertTrue((d.loc[d.stock_hour6_22_cnt == 0, "extra"] == 0).all())
        self.assertTrue((d.extra.iloc[0] == 0))

    def test_frozen_metrics(self):
        df = pd.read_csv(self.directory / "final/scored_rows.csv")
        self.assertEqual(len(df), 700)
        self.assertEqual(df.target.nunique(), 7)
        b = pd.read_csv(self.directory / "final/scores.csv")
        for m in ["week", "week2", "selected"]:
            metric = score(df.actual, df[m])
            ref = b[(b.segment == "all") & (b.model == m)].iloc[0]
            for k in metric:
                self.assertAlmostEqual(metric[k], ref[k], places=7)

    def test_api_replay(self):
        df = pd.read_csv(self.directory / "locked_predictions.csv")
        t = df[
            (df.store_id == self.payload["store_id"])
            & (df.product_id == self.payload["product_id"])
        ]
        self.assertEqual(self.client.get("/health").json()["default"], "week2")
        for query, name in [("", "week2"), ("?model=week3", "selected")]:
            r = self.client.post("/predict" + query, json=self.payload)
            self.assertEqual(r.status_code, 200)
            pts = r.json()["days"]
            self.assertEqual(len(pts), 7)
            np.testing.assert_allclose(
                [p["forecast"] for p in pts], t[name], rtol=1e-5, atol=1e-6
            )
            for p in pts:
                self.assertAlmostEqual(
                    p["base"] + sum(p["shap"].values()), p["raw_margin"], places=4
                )

    def test_bad_inputs(self):
        for hist in [
            self.payload["history"][:27],
            self.payload["history"][::-1],
            self.payload["history"][:40] + self.payload["history"][41:],
        ]:
            self.assertEqual(
                self.client.post(
                    "/predict", json={**self.payload, "history": hist}
                ).status_code,
                422,
            )

    def test_minimum_history(self):
        obj = {**self.payload, "history": self.payload["history"][-28:]}
        self.assertEqual(
            self.client.post("/predict?model=week3", json=obj).status_code, 200
        )


if __name__ == "__main__":
    unittest.main()
