"""Local CloudGauge server, JSON API, CSV download and portable HTML builder."""

import argparse
import csv
import io
import json
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from model import demo, save, load, analyze, metrics, INJECTIONS

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"


def json_data(data):
    return json.dumps(data, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")


def page(data):
    return (
        (WEB / "index.html")
        .read_text(encoding="utf8")
        .replace("/* STYLE */", (WEB / "style.css").read_text(encoding="utf8"))
        .replace("/* LOGIC */", (WEB / "ui.js").read_text(encoding="utf8"))
        .replace("/* DATA */", json_data(data))
    )


def costs_csv(data):
    f = io.StringIO(newline="")
    w = csv.writer(f)
    w.writerow(["date_utc", "service", "unblended_usd", "day_estimated", "day_spike"])
    for d in data["days"]:
        for s, v in sorted(d["costs"].items()):
            label = "'" + s if s.lstrip().startswith(("=", "-", "+", "@")) else s
            w.writerow([d["day"], label, v, int(d["estimated"]), int(d["spike"])])
    return f.getvalue()


def snapshot(aws=False):
    path = ROOT / ".local" / ("aws.sqlite3" if aws else "demo.sqlite3")
    if not aws and not path.exists():
        save(demo(), path)
    return analyze(load(path))


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlsplit(self.path).path
        if path not in ("/", "/api/v1/snapshot", "/metrics", "/health", "/costs.csv"):
            return self.send_error(404)
        try:
            data = snapshot(self.server.aws)
        except Exception:
            return self.send_error(503, "Snapshot unavailable")
        mime, content = {
            "/": ("text/html", lambda: page(data)),
            "/api/v1/snapshot": ("application/json", lambda: json_data(data)),
            "/metrics": ("text/plain; version=0.0.4", lambda: metrics(data)),
            "/health": ("application/json", lambda: '{"status":"ok"}'),
            "/costs.csv": ("text/csv", lambda: costs_csv(data)),
        }[path]
        body = content().encode("utf8")
        self.send_response(200)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
        )
        if path == "/costs.csv":
            self.send_header("Content-Disposition", 'attachment; filename="costs.csv"')
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--aws", action="store_true", help="Read the private local AWS snapshot")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument(
        "--container", action="store_true", help="Only inside Docker with loopback publishing"
    )
    p.add_argument("--open", action="store_true", help="Open a browser")
    p.add_argument(
        "--build-demo", action="store_true", help="Rebuild offline demo and CSV files"
    )
    args = p.parse_args()
    if args.build_demo:
        raw = demo()
        data = analyze(raw)
        (ROOT / "CloudGauge.html").write_text(page(data), encoding="utf8")
        (ROOT / "data").mkdir(exist_ok=True)
        (ROOT / "data/demo-costs.csv").write_text(costs_csv(data), encoding="utf8", newline="")
        with (ROOT / "data/demo-cpu.csv").open("w", newline="", encoding="utf8") as f:
            w = csv.writer(f)
            w.writerow(["machine", "hour_index", "cpu_percent"])
            for m in data["machines"]:
                for i, v in enumerate(m["values"]):
                    w.writerow([m["name"], i, v])
        with (ROOT / "data/events.csv").open("w", newline="", encoding="utf8") as f:
            w = csv.writer(f)
            w.writerow(["date_utc", "service", "injected_usd"])
            for day_index, (service_index, extra) in INJECTIONS.items():
                row = raw["days"][day_index]
                w.writerow([row["day"], list(row["costs"])[service_index], extra])
        return
    if args.container and args.aws:
        p.error("Private snapshots must stay on loopback. Omit --container.")
    try:
        snapshot(args.aws)
    except (ValueError, FileNotFoundError) as e:
        p.error(str(e))
    with ThreadingHTTPServer(
        ("0.0.0.0" if args.container else "127.0.0.1", args.port), Handler
    ) as server:
        server.aws = args.aws
        url = "http://127.0.0.1:" + str(args.port)
        print("CloudGauge | " + url + " | Ctrl+C to stop", flush=True)
        if args.open:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
