"""Optional offline SDK/metrics checks. Run from the project root with -m tests.verify_integrations."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import boto3
from botocore.stub import Stubber
from prometheus_client.parser import text_string_to_metric_families
import yaml
from model import demo, analyze, metrics
from collect import fetch


def main():
    # Stubbed clients with dummy strings. No credential lookup or remote service.
    session = boto3.Session(aws_access_key_id="offline", aws_secret_access_key="offline")
    ce = session.client("ce", region_name="us-east-1")
    cw = session.client("cloudwatch", region_name="ap-south-1")
    now = datetime(2026, 12, 31, tzinfo=timezone.utc)
    rows = []
    for i in range(60):
        start = now - timedelta(days=60 - i)
        rows.append(
            {
                "TimePeriod": {
                    "Start": start.date().isoformat(),
                    "End": (start + timedelta(days=1)).date().isoformat(),
                },
                "Groups": [
                    {
                        "Keys": ["Amazon S3"],
                        "Metrics": {"UnblendedCost": {"Amount": "1.00", "Unit": "USD"}},
                    }
                ],
                "Estimated": False,
            }
        )
    with Stubber(ce) as billing, Stubber(cw) as cpu:
        billing.add_response("get_cost_and_usage", {"ResultsByTime": rows})
        cpu.add_response(
            "get_metric_statistics",
            {"Datapoints": [{"Average": 12.5, "Timestamp": now - timedelta(hours=1)}]},
        )
        raw = fetch(ce, cw, ["i-00000000000000000"], "ap-south-1", now)
        assert analyze(raw)["forecast"] == 30
        assert raw["machines"]["i-00000000000000000"][-1] == 12.5
        billing.assert_no_pending_responses()
        cpu.assert_no_pending_responses()
    print("AWS SDK accepted the stubbed requests and responses.")
    services = yaml.safe_load(Path("compose.yaml").read_text())["services"]
    assert set(services) == {"app", "prometheus", "grafana"}
    for f in Path("infra").rglob("*.y*ml"):
        yaml.safe_load(f.read_text())
    samples = {f.name for f in text_string_to_metric_families(metrics(analyze(demo())))}
    board = json.loads(Path("infra/grafana/boards/cloudgauge.json").read_text())
    assert samples == {p["targets"][0]["expr"] for p in board["panels"]}
    src = yaml.safe_load(
        Path("infra/grafana/provisioning/datasources/prometheus.yaml").read_text()
    )
    assert all(p["datasource"]["uid"] == src["datasources"][0]["uid"] for p in board["panels"])
    print("YAML parsed. All six dashboard queries match the exported Prometheus gauges.")


if __name__ == "__main__":
    main()
