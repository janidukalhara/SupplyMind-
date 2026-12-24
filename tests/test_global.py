import json, os, sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "week3"))
import secrets

os.environ.setdefault("ENGINE_KEY", secrets.token_hex(24))
from engine import app, model, matrix, np, MODELS
from fastapi.testclient import TestClient


class GlobalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((ROOT / "web/seed.json").read_text())

    def test_seed_and_native_contributions(self):
        self.assertEqual(
            self.data,
            json.loads((ROOT / "api/src/main/resources/seed.json").read_text()),
        )
        items = self.data["items"]
        self.assertEqual(len(items), 36)
        x = matrix(
            *(
                np.array([b[k] for b in items], dtype=np.float32)
                for k in ["history", "outages"]
            ),
            "2024-06-25"
        )
        self.assertEqual(x.shape, (252, 19))
        raw = model.predict(x, num_threads=2)
        np.testing.assert_allclose(
            raw, model.predict(x, num_threads=2, pred_contrib=True).sum(1), atol=1e-6
        )
        np.testing.assert_allclose(
            np.maximum(raw, 0).reshape(-1, 7), [b["forecast"] for b in items], atol=1e-5
        )

    def test_representation(self):
        x = np.arange(28, dtype=np.float32)[None, :]
        f = matrix(x, x * 0, "2024-06-25")
        self.assertEqual(f.sales_lag7.tolist(), list(range(21, 28)))
        self.assertEqual(f.weekday.tolist(), [2, 3, 4, 5, 6, 0, 1])

    def test_constraints(self):
        with TestClient(app) as c:
            self.assertEqual(c.post("/forecast", json={}).status_code, 401)
            c.headers.update({"X-Engine-Key": os.getenv("ENGINE_KEY", "local")})
            self.assertEqual(c.post("/forecast", json={}).status_code, 422)
            route = dict(item=12, surplus=18, fixed=1, rate=2, arrival=3)
            plan = dict(
                pack=6, demand=[4] * 7, routes=[route], budget=28, space=30, penalty=100
            )
            result = c.post("/optimize", json=plan).json()
            self.assertEqual((result["cost"], result["unmet"]), (25, 16))
            self.assertEqual(
                c.post(
                    "/optimize", json={**plan, "routes": [route, route]}
                ).status_code,
                422,
            )
            self.assertEqual(
                c.post("/optimize", json={**plan, "routes": []}).json()["unmet"], 28
            )


if __name__ == "__main__":
    unittest.main()
