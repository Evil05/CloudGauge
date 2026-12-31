"""Live local stack check. Start the supplied Compose project first."""

import base64
import json
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen
from urllib.parse import urlencode


def read(port, path, auth=None):
    headers = {"Authorization": auth} if auth else {}
    with urlopen(Request(f"http://127.0.0.1:{port}" + path, headers=headers), timeout=4) as r:
        return json.load(r)


def main():
    settings = dict(
        line.split("=", 1)
        for line in Path(".env").read_text().splitlines()
        if "=" in line and not line.startswith("#")
    )
    auth = (
        "Basic " + base64.b64encode(("admin:" + settings["GRAFANA_PASSWORD"]).encode()).decode()
    )
    for _ in range(30):
        try:
            health = read(8000, "/health")
            results = read(
                9090, "/api/v1/query?" + urlencode({"query": "cloudgauge_spend_usd"})
            )["data"]["result"]
            dashboard = read(3000, "/api/dashboards/uid/cloudgauge-demo", auth)["dashboard"]
            query = read(
                3000,
                "/api/datasources/proxy/uid/cg-prom/api/v1/query?"
                + urlencode({"query": "cloudgauge_spikes"}),
                auth,
            )["data"]["result"]
            if (
                health["status"] == "ok"
                and len(dashboard["panels"]) == 6
                and results
                and abs(float(results[0]["value"][1]) - 1221.28) < 1e-6
                and query
                and float(query[0]["value"][1]) == 3
            ):
                print(
                    "OK. App healthy, Prometheus has USD 1221.28, Grafana has six panels and sees three spikes."
                )
                return
        except (URLError, KeyError, ValueError, TimeoutError):
            pass
        time.sleep(3)
    raise SystemExit(
        "Stack check failed. Inspect docker compose ps, logs, .env and the Prometheus targets page."
    )


if __name__ == "__main__":
    main()
