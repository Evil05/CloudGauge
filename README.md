# CloudGauge

CloudGauge is a read-only dashboard for investigating AWS spending spikes and EC2 CPU usage. It combines service-level cost comparisons, a 30-day forecast, budget alerts and hourly CPU charts. The built-in demo uses entirely synthetic data.

**[Download the offline dashboard](https://github.com/Evil05/CloudGauge/raw/refs/heads/main/CloudGauge.html)** and open the saved file in a browser. No account, credentials or package installation are needed.

## 1. Run locally

Clone this repository or extract a source ZIP. For the Python app, open the CloudGauge directory in a terminal. Use Python 3.11–3.13 with SQLite. On Windows, you can also double-click **Start-Windows.bat**.

```powershell
py -3 --version
py -3 app.py --open
```

On macOS or Linux use `python3` instead of `py -3`. Throughout these notes, `python` means the same interpreter. Open http://127.0.0.1:8000 if the browser does not open. Leave the terminal running. Stop with Ctrl+C. To use a different port, add `--port 8080`. The demo does not need pip, AWS, Grafana, or Docker.

## 2. Give a 90-second demo

1. Check the **Synthetic demo** label. The default December 1–30 view totals **$1,221.28**. Three days are flagged.
2. Select **Alerts → Investigate** for 27 December. Daily cost was **$77.05** and the previous seven-day median was **$38.79**. S3 was **$44.21** above its own earlier mean. These comparisons use different baselines.
3. Open **Instances**. The batch worker has three consecutive high hours. Reports has only 129 readings out of 168. Its missing hours are unknown.
4. In **Overview → Edit budget**, change $1,200 to $1,500. The $1,377 forecast stays fixed. The warning disappears and $123 remains. Reloading restores the original target.
5. Export a 7-day cost CSV. It contains 35 data rows. CPU exports cover the last 168 hours per instance. All dates use UTC.

## 3. Reproduce the results

```sh
python -m unittest discover -s tests -v
python evaluate.py
python app.py --build-demo
```

The first command runs 15 tests without internet. The second compares detection thresholds and forecasts. The last rebuilds the portable HTML and three synthetic CSV files from source. It never exports the private AWS database. The demo database is cached in `.local/demo.sqlite3`. If you change the generator, stop the server, rename just that file and restart. Editing CSV files does not change the app.

For optional SDK and metrics checks in a virtual environment, install dependencies and run the stubbed tests. These do not access AWS.

```sh
python -m pip install -r requirements-aws.txt prometheus-client PyYAML
python -m tests.verify_integrations
```

## 4. Architecture and documentation

| File | Purpose |
|---|---|
| [AWS setup](docs/AWS.md) | Optional paid read-only import, IAM, privacy, troubleshooting |
| [Docker and Grafana](docs/STACK.md) | Local demo deployment, validation and shutdown |
| [Data dictionary](docs/DATA.md) | SQL tables, endpoints, CSV fields and limitations |
| model.py | Synthetic workload, SQLite, rules and Prometheus metrics |
| app.py | Local HTTP server, API, offline build |
| collect.py | Separate, manual AWS collector |
| evaluate.py | Historical evaluation against held-out future periods |
| web/ | HTML template, vanilla JavaScript, CSS and inline SVG charts |
| infra/ | Grafana panels, data source, Prometheus and sample IAM policy |
| tests/ and .github/workflows/ | Unit tests, optional checks and continuous integration |

## 5. Scope and privacy

This is a single-user local application. Keep the server on loopback. It has no login, TLS, external notifications or scheduling. Refreshing the dashboard only reads SQLite. Cost metrics are daily snapshots and CPU metrics are hourly averages. A service-level increase does not identify an individual instance. A CPU flag alone does not establish a saving.

Keep credentials, real AWS exports and private snapshots out of version control. The default Docker stack runs the synthetic demo only. The optional AWS collector must be run explicitly and can incur AWS API charges.

## 6. Reproducible evaluation

The 60-day simulation includes five labelled spending events. The default rule compares each day against the preceding seven-day median and requires both a 50% rise and at least $5 of additional spend. It detected four of the five events with zero false alarms in this workload.

| Forecast input | Mean absolute error for the next 30 days |
|---|---:|
| Previous day | $211.07 |
| Previous 7 days | $94.50 |
| Previous 14 days | $118.53 |

These results use 17 overlapping forecast windows on one synthetic series. They do not establish performance or savings on a live AWS account.
