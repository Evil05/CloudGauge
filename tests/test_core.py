"""Standard library unit tests, HTTP integration checks and mocked AWS calls."""

import csv
import io
import json
import tempfile
import threading
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import Mock
from urllib.request import urlopen
from urllib.error import HTTPError
import app
from model import demo, save, load, analyze, cpu_status, metrics
from collect import fetch
from evaluate import scores, backtest


class Rules(unittest.TestCase):
    def setUp(self):
        self.raw = demo()

    def test_repeatable(self):
        self.assertEqual(demo(), self.raw)
        self.assertEqual(len(self.raw["days"]), 60)
        self.assertEqual(len(self.raw["machines"]), 4)

    def test_demo_findings(self):
        a = analyze(self.raw)
        self.assertAlmostEqual(sum(d["total"] for d in a["days"][-30:]), 1221.28)
        self.assertEqual(a["forecast"], 1377)
        spikes = [d for d in a["days"][-30:] if d["spike"]]
        self.assertEqual(len(spikes), 3)
        self.assertAlmostEqual(spikes[-1]["changes"]["Amazon S3"], 44.212857)
        self.assertEqual(spikes[-1]["baseline"], 38.79)

    def test_boundaries(self):
        for i, d in enumerate(self.raw["days"]):
            d["costs"] = {"A": 15 if i == 7 else 10}
        a = analyze(self.raw)["days"]
        self.assertTrue(a[7]["spike"])
        self.assertTrue(all(d["baseline"] is None and not d["spike"] for d in a[:7]))
        self.raw["days"][7]["costs"] = {"A": 14.99}
        self.assertFalse(analyze(self.raw)["days"][7]["spike"])

    def test_absolute_floor(self):
        for d in self.raw["days"]:
            d["costs"] = {}
        self.raw["days"][7]["costs"] = {"new": 4.99}
        self.assertFalse(analyze(self.raw)["days"][7]["spike"])
        self.raw["days"][7]["costs"] = {"new": 5.00}
        self.assertTrue(analyze(self.raw)["days"][7]["spike"])

    def test_future_cannot_change_prior_alert(self):
        before = analyze(self.raw)["days"]
        self.raw["days"][-1]["costs"] = {"X": 100000}
        self.assertEqual(analyze(self.raw)["days"][:-1], before[:-1])

    def test_cpu_status(self):
        self.assertEqual(cpu_status([10] * 168)["status"], "Normal")
        self.assertEqual(cpu_status([0] * 165 + [80] * 3)["status"], "High CPU")
        self.assertEqual(cpu_status([5] * 152 + [None] * 16)["status"], "Low CPU")
        self.assertEqual(cpu_status([None] * 17 + [99] * 151)["status"], "Data gap")
        self.assertIsNone(cpu_status([None] * 168)["average"])
        self.assertEqual(cpu_status([20] * 160 + [None] * 8)["average"], 20)

    def test_benchmark(self):
        self.assertEqual(scores(self.raw, 1.5)[:3], (4, 0, 1))
        self.assertEqual([len(v) for v in backtest(self.raw).values()], [17, 17, 17])

    def test_storage_and_rejection(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / "db"
            save(self.raw, db)
            self.assertEqual(load(db), self.raw)
            self.raw["days"][3]["day"] = self.raw["days"][2]["day"]
            with self.assertRaises(ValueError):
                save(self.raw, db)
            self.assertEqual(load(db), demo())

    def test_no_private_export_or_injection(self):
        self.raw["days"][0]["costs"] = {"=BAD</script>": -4}
        a = analyze(self.raw)
        self.assertNotIn("</script>", app.json_data(a))
        self.assertIn("'=BAD", app.costs_csv(a))
        self.assertIn("cloudgauge_spikes 3", metrics(a))


class AWS(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 31, 6, 42, tzinfo=timezone.utc)
        self.ce = Mock()
        self.cw = Mock()
        self.periods = [
            dict(
                TimePeriod={"Start": d["day"]},
                Estimated=True,
                Groups=[
                    {
                        "Keys": ["Storage"],
                        "Metrics": {"UnblendedCost": {"Unit": "USD", "Amount": "1.25"}},
                    }
                ],
            )
            for d in demo()["days"]
        ]

    def read(self, ids=()):
        return fetch(self.ce, self.cw, ids, "ap-south-1", self.now)

    def test_pages_utc_and_missing_hours(self):
        self.ce.get_cost_and_usage.side_effect = [
            dict(ResultsByTime=self.periods, NextPageToken="page2"),
            dict(ResultsByTime=self.periods[-1:]),
        ]
        end = self.now.replace(minute=0)
        self.cw.get_metric_statistics.return_value = {
            "Datapoints": [
                {"Timestamp": end - timedelta(hours=1), "Average": 55},
                {"Timestamp": end - timedelta(hours=3), "Average": 32},
            ]
        }
        raw = self.read(["example"])
        self.assertEqual(self.ce.get_cost_and_usage.call_args.kwargs["NextPageToken"], "page2")
        self.assertEqual(
            self.ce.get_cost_and_usage.call_args.kwargs["TimePeriod"],
            {"Start": "2026-11-01", "End": "2026-12-31"},
        )
        self.assertEqual(raw["days"][-1]["costs"]["Storage"], 2.5)
        self.assertTrue(raw["days"][0]["estimated"])
        self.assertEqual(raw["machines"]["example"][-3:], [32, None, 55])
        self.assertEqual(self.cw.get_metric_statistics.call_args.kwargs["EndTime"], end)

    def test_no_ec2_required(self):
        self.ce.get_cost_and_usage.return_value = dict(ResultsByTime=self.periods)
        self.assertEqual(self.read()["machines"], {})
        self.cw.get_metric_statistics.assert_not_called()

    def test_missing_day(self):
        self.ce.get_cost_and_usage.return_value = dict(ResultsByTime=self.periods[1:])
        with self.assertRaises(ValueError):
            self.read()

    def test_currency_guard(self):
        self.periods[0]["Groups"][0]["Metrics"]["UnblendedCost"]["Unit"] = "EUR"
        self.ce.get_cost_and_usage.return_value = dict(ResultsByTime=self.periods)
        with self.assertRaises(ValueError):
            self.read()

    def test_pagination_guard(self):
        self.ce.get_cost_and_usage.return_value = dict(ResultsByTime=[], NextPageToken="repeat")
        with self.assertRaises(ValueError):
            self.read()
        self.assertEqual(self.ce.get_cost_and_usage.call_count, 2)


class HTTP(unittest.TestCase):
    def test_routes(self):
        app.snapshot(False)
        with app.ThreadingHTTPServer(("127.0.0.1", 0), app.Handler) as server:
            server.aws = False
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()

            def get(path):
                with urlopen(
                    "http://127.0.0.1:" + str(server.server_port) + path, timeout=5
                ) as r:
                    return r.read().decode()

            try:
                self.assertEqual(json.loads(get("/health")), {"status": "ok"})
                self.assertIn("CloudGauge", get("/"))
                self.assertEqual(len(json.loads(get("/api/v1/snapshot"))["days"]), 60)
                self.assertEqual(len(list(csv.reader(io.StringIO(get("/costs.csv"))))), 301)
                self.assertIn("cloudgauge_forecast_usd 1377", get("/metrics"))
                with self.assertRaises(HTTPError) as ctx:
                    get("/.local/aws.sqlite3")
                self.assertEqual(ctx.exception.code, 404)
            finally:
                server.shutdown()
                worker.join()


if __name__ == "__main__":
    unittest.main()
