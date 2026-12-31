# Data dictionary and API

## SQLite

One SQLite file holds one snapshot. The demo and AWS use distinct files under `.local/`. Python creates the schema in model.py. Dates follow ISO 8601 in UTC. Each import validates the input before replacing the tables in one transaction.

| Table | Key and fields |
|---|---|
| snapshot | One logical row with source, region, captured and cpu_end. The last timestamp is exclusive. |
| days | day (primary key), estimated (0 or 1) |
| costs | day (foreign key to days), service, usd. Composite key (day, service). Negative credits are retained. |
| machines | name (primary key). Synthetic name or AWS instance ID. |
| cpu | name (foreign key to machines), hour_index, pct. Composite key (name, hour_index). Missing values are NULL. |

The data model deliberately keeps service costs separate from machine IDs. Matching an EC2 charge to one VM requires additional resource-level data. Day totals and service differences are rounded to six decimal places for analysis. Use decimal arithmetic and a reconciled billing source for accounting.

Example queries for a SQLite editor on the demo database:

```sql
SELECT day, ROUND(SUM(usd),2) AS total_usd
FROM costs
GROUP BY day ORDER BY total_usd DESC LIMIT 5;

SELECT name, COUNT(pct) AS observed, ROUND(AVG(pct),1) AS mean_pct
FROM cpu GROUP BY name ORDER BY observed ASC;
```

## HTTP contract

Use GET on 127.0.0.1:8000. No POST, database download, resource modification or AWS trigger is exposed. The server is for local development without authentication.

| Path | Response |
|---|---|
| / | Interactive HTML with the current snapshot embedded |
| /health | JSON status ok when the snapshot can be read, HTTP 503 if unavailable |
| /api/v1/snapshot | JSON containing days, services, machines, forecast, default budget, source, region and timestamps |
| /costs.csv | All 60 days in long form. The UI export follows the chosen range. |
| /metrics | Prometheus text, 30-day and weekly gauges independent of browser filters |

The 60 daily records contain costs by service, total, estimated, baseline, spike and changes. Baseline is null for the first seven dates. Each machine has a name, a 168-slot values array, its average, observed count and status. The server returns the default budget. Browser edits are temporary and never modify this API.

## CSV and labels

- data/demo-costs.csv has 300 rows. Columns are date_utc, service, unblended_usd, day_estimated and day_spike. The last field is a **prediction** repeated on all rows of that day.
- data/demo-cpu.csv has 672 slots with machine, hour_index and cpu_percent. Index 0 starts 24 Dec 2026 at 00:00 UTC. Index 167 starts 30 Dec at 23:00 UTC. Blank values represent 39 missing readings. The UI exports hourly ISO timestamps.
- data/events.csv holds the five injected synthetic event labels. These labels are for evaluation only. The time series comes from demo() in model.py, with fixed seed 73. evaluate.py reads the injection metadata and never uses day_spike as ground truth.
- The donut displays each positive service total divided by the sum of positive service totals. Net spend retains credits. The budget compares the projection against a local threshold.

## Evaluation notes

The first seven cost dates cannot be scored. Later dates use only prior values. Overlapping forecast windows reuse many of the same observations. Treat the 17 evaluations as descriptive evidence on a single small simulation. The exercise does not establish accuracy for a real AWS account.
