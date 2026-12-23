import unittest, tempfile
from run import *


class TestPipeline(unittest.TestCase):
    def setUp(self):
        self.x = validate(synthetic(4), 4)

    def test_unique(self):
        with self.assertRaises(ValueError):
            validate(pd.concat([self.x, self.x.iloc[:1]]), 4)

    def test_missing(self):
        with self.assertRaises(ValueError):
            validate(self.x.iloc[1:], 4)

    def test_time(self):
        x = self.x.copy()
        c = x.dt.min() + pd.Timedelta(days=68)
        a = forecast(design(x), c)
        x.loc[x.dt.gt(c), "sale_amount"] = 99999.0
        b = forecast(design(x), c)
        pd.testing.assert_frame_equal(a[F + ["boosted"]], b[F + ["boosted"]])
        self.assertEqual(len(a), 28)
        self.assertTrue((a.target > c).all())
        self.assertTrue((a.loc[a.h == 7, "last"] == a.loc[a.h == 7, "week"]).all())

    def test_parquet(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "train.parquet"
            self.x.sample(frac=1, random_state=1).to_parquet(path, index=False)
            y, k = sample(path, 2)
            self.assertEqual(len(validate(y, 2)), 180)

    def test_zero(self):
        z = pd.DataFrame({"actual": [0.0, 0.0], "week": [0.0, 1.0]})
        self.assertIsNone(metric(z, "week")["wape_pct"])


if __name__ == "__main__":
    unittest.main()
