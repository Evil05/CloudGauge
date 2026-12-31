# Docker, Prometheus and Grafana

This optional, local Compose stack always uses synthetic data. Start Docker Desktop with Linux containers or Docker Engine with Compose v2. The first run downloads images. Ensure ports 8000, 9090 and 3000 are free. Stop any standalone app server first.

From the project root run these commands. Substitute `py -3` on Windows or `python3` on Linux as needed.

```sh
python setup_stack.py
docker compose config --quiet
docker compose up -d --build
docker compose ps
python check_stack.py
```

The first command creates a local random password in the hidden file `.env` unless it already exists. Use **admin** and the value after GRAFANA_PASSWORD= to sign in. Keep the file private. Use the original password while containers exist. Configuration output without --quiet can disclose credentials.

1. Open [the app](http://127.0.0.1:8000) and inspect [its metrics](http://127.0.0.1:8000/metrics).
2. Check [Prometheus targets](http://127.0.0.1:9090/targets). Wait for the cloudgauge target to be UP. Query `cloudgauge_spend_usd` and expect 1221.28.
3. Open the [Grafana dashboard](http://127.0.0.1:3000/d/cloudgauge-demo/cloudgauge) or search Dashboards for CloudGauge. Expect six panels. The snapshot is static, so repeated scrapes give the same results.
4. `check_stack.py` checks app health, the scraped total, dashboard provisioning and a query through the Grafana proxy. The CI workflow also runs this check. Record a successful run before claiming a deployment.
5. Stop with `docker compose down`. This demo does not guarantee retention of manual dashboard edits. Save any changes to JSON before removing containers.

If a port conflicts, stop the conflicting project. For troubleshooting run `docker compose logs --tail 40 app prometheus grafana` locally. Check the service names and the provisioning files. Do not share unredacted logs. The images use moving tags for convenience. After your first successful test, record the exact images with `docker compose images` and pin the tested digests for reproducible deployments.

**Verification boundary.** The supplied files were checked for YAML/JSON structure, Prometheus parsing, data source UID and query consistency. Container startup and Grafana rendering still need a Docker host. All published ports bind to localhost. Do not publish this stack to the public internet.

[Grafana provisioning](https://grafana.com/docs/grafana/latest/administration/provisioning/) · [Prometheus configuration](https://prometheus.io/docs/prometheus/latest/configuration/configuration/) · [Docker Compose environment variables](https://docs.docker.com/compose/how-tos/environment-variables/variable-interpolation/)
