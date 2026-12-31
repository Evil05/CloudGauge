"""Dataset, SQLite storage and explainable analysis. Standard library only."""

from __future__ import annotations
import math
import random
import sqlite3
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
from statistics import mean, median

HOURS = 168
DAYS = 60
DEFAULT_BUDGET = 1200
INJECTIONS = {13: (1, 29), 23: (2, 14), 36: (0, 39), 46: (1, 35), 56: (2, 46)}
SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshot(source TEXT, region TEXT, captured TEXT, cpu_end TEXT);
CREATE TABLE IF NOT EXISTS days(day TEXT PRIMARY KEY, estimated INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS costs(day TEXT REFERENCES days, service TEXT, usd REAL NOT NULL,
                                 PRIMARY KEY(day,service));
CREATE TABLE IF NOT EXISTS machines(name TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS cpu(name TEXT REFERENCES machines, hour_index INTEGER,
                               pct REAL CHECK(pct BETWEEN 0 AND 100),
                               PRIMARY KEY(name,hour_index));
"""


def demo():
    """A repeatable fictional workload. Event truth is kept out of the detector."""
    rng = random.Random(73)
    start = date(2026, 11, 1)
    services = ["Amazon EC2", "Amazon RDS", "Amazon S3", "AWS Lambda", "CloudFront"]
    days = []
    for i in range(DAYS):
        d = start + timedelta(days=i)
        factor = (0.76 if d.weekday() >= 5 else 1) * (0.88 + i * 0.004)
        amounts = [round(v * factor * rng.uniform(0.83, 1.17), 2) for v in [15, 9, 6, 4, 3]]
        if i in INJECTIONS:
            k, extra = INJECTIONS[i]
            amounts[k] += extra
        days.append(
            {"day": d.isoformat(), "estimated": False, "costs": dict(zip(services, amounts))}
        )
    machines = {}
    for name, base, amplitude in [
        ("api-prod-01", 41, 19),
        ("batch-worker-02", 57, 16),
        ("staging-web-01", 4, 1.8),
        ("reports-01", 25, 14),
    ]:
        samples = []
        for t in range(HOURS):
            value = base + amplitude * (math.sin(t * math.pi / 12) + rng.uniform(-0.55, 0.55))
            if name == "batch-worker-02" and t >= 164:
                value = rng.uniform(86, 96)
            missing = name == "reports-01" and 65 <= t < 104
            samples.append(None if missing else round(value, 1))
        machines[name] = samples
    return dict(
        source="Synthetic demo",
        region="ap-south-1",
        captured="2026-12-31T00:00:00Z",
        cpu_end="2026-12-31T00:00:00Z",
        days=days,
        machines=machines,
    )


def validate(raw):
    days = raw["days"]
    if len(days) != DAYS:
        raise ValueError("Expected 60 complete daily buckets. Previous snapshot was kept.")
    start = date.fromisoformat(days[0]["day"])
    for i, r in enumerate(days):
        if r["day"] != (start + timedelta(days=i)).isoformat():
            raise ValueError("Missing, duplicate or unsorted dates")
        for s, cost in r["costs"].items():
            if not s or not math.isfinite(cost):
                raise ValueError("Bad service or non-finite cost")
    for name, values in raw["machines"].items():
        if (
            not name
            or len(values) != HOURS
            or any(v is not None and not 0 <= v <= 100 for v in values)
        ):
            raise ValueError("Invalid CPU series")


def save(raw, filename):
    """Replace one complete snapshot atomically. Keep old data on failure."""
    validate(raw)
    Path(filename).parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(filename)) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript(SCHEMA)
        with db:
            for table in ("cpu", "machines", "costs", "days", "snapshot"):
                db.execute("DELETE FROM " + table)
            db.execute(
                "INSERT INTO snapshot VALUES(?,?,?,?)",
                tuple(raw[k] for k in ("source", "region", "captured", "cpu_end")),
            )
            for r in raw["days"]:
                db.execute("INSERT INTO days VALUES(?,?)", (r["day"], int(r["estimated"])))
                db.executemany(
                    "INSERT INTO costs VALUES(?,?,?)",
                    [(r["day"], s, v) for s, v in r["costs"].items()],
                )
            for name, series in raw["machines"].items():
                db.execute("INSERT INTO machines VALUES(?)", (name,))
                db.executemany(
                    "INSERT INTO cpu VALUES(?,?,?)",
                    [(name, i, v) for i, v in enumerate(series)],
                )


def load(filename):
    if not Path(filename).is_file():
        raise FileNotFoundError("No snapshot. Run the collector first or omit --aws.")
    with closing(sqlite3.connect(filename)) as db:
        db.execute("BEGIN")
        meta = db.execute("SELECT * FROM snapshot").fetchone()
        if not meta:
            raise ValueError("Empty snapshot")
        raw = dict(zip(("source", "region", "captured", "cpu_end"), meta))
        raw["days"] = [
            dict(
                day=d,
                estimated=bool(e),
                costs=dict(
                    db.execute(
                        "SELECT service,usd FROM costs WHERE day=? ORDER BY service", (d,)
                    )
                ),
            )
            for d, e in db.execute("SELECT day,estimated FROM days ORDER BY day")
        ]
        raw["machines"] = {
            n: [
                v
                for (v,) in db.execute(
                    "SELECT pct FROM cpu WHERE name=? ORDER BY hour_index", (n,)
                )
            ]
            for (n,) in db.execute("SELECT name FROM machines ORDER BY name")
        }
    validate(raw)
    return raw


def cpu_status(values):
    available = [v for v in values if v is not None]
    average = round(mean(available), 3) if available else None
    if len(available) < math.ceil(0.9 * HOURS):
        status = "Data gap"
    elif all(v is not None and v >= 80 for v in values[-3:]):
        status = "High CPU"
    elif mean(available) < 10:
        status = "Low CPU"
    else:
        status = "Normal"
    return dict(values=values, average=average, observed=len(available), status=status)


def analyze(raw, multiplier=1.5, minimum=5):
    validate(raw)
    services = sorted({s for d in raw["days"] for s in d["costs"]})
    days = []
    for row in raw["days"]:
        cost = row["costs"]
        total = round(math.fsum(cost.values()), 6)
        base = None
        spike = False
        changes = {}
        if len(days) >= 7:
            past = days[-7:]
            base = median(d["total"] for d in past)
            # For zero or negative baselines, use only the absolute floor.
            spike = total >= base + minimum and total >= base * multiplier and total > 0
            changes = {
                s: round(cost.get(s, 0) - mean(d["costs"].get(s, 0) for d in past), 6)
                for s in sorted(set(cost).union(*(d["costs"] for d in past)))
            }
        days.append(dict(**row, total=total, baseline=base, spike=spike, changes=changes))
    return dict(
        **{k: raw[k] for k in ("source", "captured", "region", "cpu_end")},
        services=services,
        days=days,
        forecast=round(30 * mean(d["total"] for d in days[-7:]), 6),
        budget=DEFAULT_BUDGET,
        machines=[dict(name=n, **cpu_status(v)) for n, v in sorted(raw["machines"].items())],
    )


def prom_label(s):
    return s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def metrics(data):
    """Expose gauges from the latest local snapshot. Never contact AWS here."""
    last = data["days"][-30:]
    lines = []

    def gauge(name, help_text, values):
        name = "cloudgauge_" + name
        lines.extend([f"# HELP {name} {help_text}", f"# TYPE {name} gauge"])
        for labels, v in values:
            if v is not None:
                lines.append(f"{name}{labels} {v}")

    gauge(
        "spend_usd",
        "Last 30 reported days in USD.",
        [("", round(sum(d["total"] for d in last), 6))],
    )
    gauge("forecast_usd", "Next 30 days at the last 7 day mean.", [("", data["forecast"])])
    gauge("spikes", "Cost spikes in the last 30 days.", [("", sum(d["spike"] for d in last))])
    gauge(
        "service_usd",
        "Last 30 days by service.",
        [
            (
                '{service="' + prom_label(s) + '"}',
                round(sum(d["costs"].get(s, 0) for d in last), 6),
            )
            for s in data["services"]
        ],
    )
    gauge(
        "cpu_ratio",
        "Mean of observed hourly CPU averages over 7 days.",
        [
            ('{machine="' + prom_label(m["name"]) + '"}', m["average"] / 100)
            for m in data["machines"]
            if m["average"] is not None
        ],
    )
    gauge(
        "observed_hourly_samples",
        "Observed hourly CPU buckets over 7 days.",
        [
            ('{machine="' + prom_label(m["name"]) + '"}', m["observed"])
            for m in data["machines"]
        ],
    )
    return "\n".join(lines) + "\n"
