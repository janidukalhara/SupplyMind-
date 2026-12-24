"""Import, model and simulated SMTP tests. No outbound connections."""

import base64, io, os, sys, unittest, zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "week3"))
from business import upload, fit, send, run_infer, HTTPException, Workbook


def packet(data, name="sales.csv"):
    return dict(data=base64.b64encode(data).decode(), filename=name)


class BusinessTest(unittest.TestCase):
    def setUp(self):
        self.data = (ROOT / "web/public/sales-template.csv").read_bytes()

    def test_templates(self):
        self.assertEqual(
            upload(packet(self.data)),
            upload(
                packet(
                    (ROOT / "web/public/sales-template.xlsx").read_bytes(), "sales.xlsx"
                )
            ),
        )

    def test_validate(self):
        rows = self.data.splitlines()
        for invalid in [
            rows + [rows[-1]],
            rows[:4] + rows[5:],
            [rows[0]],
            [b"invalid"],
        ]:
            with self.assertRaises(HTTPException):
                upload(packet(b"\n".join(invalid)))
        for invalid in [self.data.replace(b"TEA01", b"=1+1"), b"a" * 2097153]:
            with self.assertRaises(HTTPException):
                upload(packet(invalid))

    def test_workbooks(self):
        d = io.BytesIO()
        with zipfile.ZipFile(d, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("large", b"0" * 16000000)
        with self.assertRaisesRegex(HTTPException, "expands"):
            upload(packet(d.getvalue(), "a.xlsx"))
        book = Workbook()
        book.active.append(self.data.decode("utf-8-sig").splitlines()[0].split(","))
        book.active.append(["=1+1"])
        for reason in ("formulas", "worksheet"):
            d = io.BytesIO()
            book.save(d)
            with self.assertRaisesRegex(HTTPException, reason):
                upload(packet(d.getvalue(), "a.xlsx"))
            book.create_sheet()

    def test_fallback(self):
        for y, expected in [([], 0), ([4, 8], 6), ([2] * 56, 2)]:
            b = dict(id=1, sales=y, outages=[0] * len(y))
            r = fit(dict(items=[b], origin="2026-03-01"))
            self.assertEqual(r["results"][0]["forecast"], [expected] * 7)
            self.assertEqual(r["chosen"], "Seasonal naive")

    def test_company_model(self):
        b = dict(id=1, sales=[10 + i // 7 * 3 for i in range(98)], outages=[0] * 98)
        r = fit(dict(items=[b], origin="2026-03-01"))
        self.assertTrue(r["model"])
        self.assertEqual(r["validationN"], 7)
        self.assertEqual(
            run_infer(
                dict(
                    item=b,
                    model=r["model"] if r["chosen"] == "Company LightGBM" else "",
                    origin=r["origin"],
                )
            ),
            r["results"][0],
        )

    def test_email(self):
        m = dict(recipient="ops@example.invalid", body="low stock")
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(send(m)["status"], "Not configured")
        with patch.dict(
            os.environ,
            dict(
                SMTP_HOST="smtp.example.invalid",
                SMTP_FROM="alerts@example.invalid",
                SMTP_USER="test",
                SMTP_PASSWORD="test",
            ),
        ), patch("business.smtplib.SMTP") as smtp:
            self.assertEqual(send(m)["status"], "Sent")
            session = smtp.return_value.__enter__.return_value
            session.starttls.assert_called_once()
            session.login.assert_called_once()
            self.assertEqual(
                session.send_message.call_args.args[0]["To"], m["recipient"]
            )
            session.send_message.side_effect = OSError("delivery failed")
            self.assertEqual(send(m)["status"], "Failed")


if __name__ == "__main__":
    unittest.main()
