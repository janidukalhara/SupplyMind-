import unittest
from prepare import clean, splits, ROOT, F, K, pd
from download import digest
import json


class WeekOne(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = ROOT / "prepared" / "reference"
        if not (cls.base / "daily.parquet").exists():
            raise unittest.SkipTest(
                "Recreate prepared/reference with prepare.py first."
            )
        cls.sample = pd.read_parquet(cls.base / "daily.parquet")
        cls.small = cls.sample.iloc[:180].copy()

    def test_real_sample(self):
        a = json.loads((self.base / "audit.json").read_text())
        self.assertEqual(digest(self.base / "daily.parquet"), a["prepared_sha256"])
        x = clean(self.sample, 100)
        self.assertEqual(int(x.zero_sales.sum()), 325)
        self.assertEqual(int(x.had_stockout_06_22.sum()), 4033)

    def test_bad_hour_vector(self):
        x = self.small.copy()
        x.at[0, "hours_sale"] = x.at[0, "hours_sale"][:-1]
        with self.assertRaisesRegex(ValueError, "24 hourly"):
            clean(x, 2)

    def test_stockout_window(self):
        x = self.small.copy()
        x.loc[0, "stock_hour6_22_cnt"] = (int(x.loc[0, "stock_hour6_22_cnt"]) + 1) % 17
        with self.assertRaisesRegex(ValueError, "Stockout window"):
            clean(x, 2)

    def test_totals(self):
        x = self.small.copy()
        x.loc[0, "sale_amount"] += 1.0
        with self.assertRaisesRegex(ValueError, "reconcile"):
            clean(x, 2)

    def test_time_and_reference(self):
        for origin, c, train, v in splits(self.sample):
            self.assertLessEqual(train.target.max(), c)
            self.assertGreater(v.target.min(), c)
            self.assertEqual(len(v), 700)
            self.assertFalse(v.duplicated(K + ["h"]).any())
            self.assertNotIn("actual", F)
            for kind, frame in [("train", train), ("validation", v)]:
                expected = pd.read_parquet(self.base / f"{kind}_{origin}.parquet")
                pd.testing.assert_frame_equal(
                    frame.reset_index(drop=True),
                    expected,
                    check_dtype=False,
                    rtol=1e-8,
                    atol=1e-10,
                )


if __name__ == "__main__":
    unittest.main()
