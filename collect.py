"""Manual, read-only AWS import. Credentials stay with the AWS SDK on the host."""

import argparse
from datetime import datetime, timezone, timedelta
from decimal import Decimal
import re
from pathlib import Path
from model import save, DAYS, HOURS


def iso(t):
    return t.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def fetch(ce, cw, ids, region, now):
    today = now.astimezone(timezone.utc).date()
    start = today - timedelta(days=DAYS)
    args = dict(
        TimePeriod={"Start": start.isoformat(), "End": today.isoformat()},
        Granularity="DAILY",
        Metrics=["UnblendedCost"],
        GroupBy=[{"Type": "DIMENSION", "Key": "SERVICE"}],
    )
    rows = {}
    tokens = set()
    for _ in range(20):
        response = ce.get_cost_and_usage(**args)
        for period in response["ResultsByTime"]:
            d = period["TimePeriod"]["Start"]
            row = rows.setdefault(d, dict(day=d, estimated=False, costs={}))
            row["estimated"] |= period.get("Estimated", False)
            for group in period.get("Groups", []):
                metric = group["Metrics"]["UnblendedCost"]
                if metric["Unit"] != "USD":
                    raise ValueError("Only USD is supported. No snapshot written.")
                s = group["Keys"][0]
                row["costs"][s] = row["costs"].get(s, Decimal(0)) + Decimal(metric["Amount"])
        token = response.get("NextPageToken")
        if not token:
            break
        if token in tokens:
            raise ValueError("Repeated page token")
        tokens.add(token)
        args["NextPageToken"] = token
    else:
        raise ValueError("Import stopped at 20 pages to limit costs")
    dates = [(start + timedelta(days=i)).isoformat() for i in range(DAYS)]
    if set(dates) != set(rows):
        raise ValueError("Missing daily cost buckets. Check Cost Explorer data availability.")
    for row in rows.values():
        row["costs"] = {k: float(v) for k, v in row["costs"].items()}
    end = now.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    begin = end - timedelta(hours=HOURS)
    machines = {}
    for name in ids:
        values = [None] * HOURS
        response = cw.get_metric_statistics(
            Namespace="AWS/EC2",
            MetricName="CPUUtilization",
            Dimensions=[{"Name": "InstanceId", "Value": name}],
            Statistics=["Average"],
            StartTime=begin,
            EndTime=end,
            Period=3600,
        )
        for point in response["Datapoints"]:
            i = int((point["Timestamp"] - begin).total_seconds() // 3600)
            if 0 <= i < HOURS:
                values[i] = round(point["Average"], 4)
        machines[name] = values
    return dict(
        source="AWS snapshot",
        captured=iso(now),
        cpu_end=iso(end),
        region=region,
        days=[rows[d] for d in dates],
        machines=machines,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--profile", required=True)
    p.add_argument("--region", default="ap-south-1", help="Region for EC2 CPU only")
    p.add_argument("--instances", nargs="*", default=[], help="Up to 10 EC2 IDs in this region")
    p.add_argument(
        "--allow-paid-api",
        required=True,
        action="store_true",
        help="Confirm AWS API requests can incur charges",
    )
    args = p.parse_args()
    ids = list(dict.fromkeys(args.instances))
    if len(ids) > 10 or any(not re.fullmatch("i-(?:[a-f0-9]{8}|[a-f0-9]{17})", i) for i in ids):
        p.error("Pass up to 10 valid EC2 instance IDs")
    try:
        import boto3
        from botocore.config import Config
        from botocore.exceptions import BotoCoreError, ClientError
    except ImportError:
        p.error(
            "Install the optional dependency with python -m pip install -r requirements-aws.txt"
        )
    try:
        cfg = Config(retries={"total_max_attempts": 1}, connect_timeout=8, read_timeout=45)
        session = boto3.Session(profile_name=args.profile)
        ce = session.client("ce", region_name="us-east-1", config=cfg)
        cw = session.client("cloudwatch", region_name=args.region, config=cfg) if ids else None
        raw = fetch(ce, cw, ids, args.region, datetime.now(timezone.utc))
        save(raw, Path(__file__).resolve().parent / ".local/aws.sqlite3")
    except ClientError as error:
        p.error(
            "AWS returned "
            + error.response["Error"]["Code"]
            + ". Check permissions and data readiness."
        )
    except BotoCoreError as error:
        p.error(type(error).__name__ + ". Check profile, session, region and network.")
    except ValueError as error:
        p.error(str(error))
    print(
        "Saved private snapshot. Start or reload python app.py --aws. Do not publish .local/."
    )


if __name__ == "__main__":
    main()
