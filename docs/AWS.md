# Optional AWS import

The sample project works without an AWS account. Use this extension only with permission to see the relevant billing data. There is no reason to create billable EC2 instances for a demo.

## 1. Decide on scope and charges

- The collector reads **60 elapsed UTC days** of unblended cost by service from the account's primary billing view. A management account may expose linked accounts. Use an approved sandbox or a member account with appropriate access. The app accepts USD only.
- The AWS pricing page currently lists **USD 0.01 per primary-view Cost Explorer API request**. Pagination incurs additional requests. The code stops at 20 pages and disables automatic SDK retries. That limit applies per invocation and only to the cost query. CloudWatch requests and existing resources may have separate costs. Confirm current rates before running.
- An authorized administrator can enable Cost Explorer in the billing console. The current month may take about 24 hours and prior history longer. The collector rejects missing daily buckets. It preserves the previous snapshot if a fetch fails.
- CPU is optional. Supply up to ten existing EC2 instance IDs in one selected region. CPU and billing have different scopes. There is no per-instance billing allocation.

## 2. Use temporary access

Ask the account owner to review [the sample policy](../infra/read-only-policy.json) for an existing limited permission set or role. It grants ce:GetCostAndUsage plus cloudwatch:GetMetricStatistics in ap-south-1. For another EC2 region, update the region condition and CLI option together. For billing alone, omit the CloudWatch statement. Resource "*" allows broad reads for those actions. The list of instance IDs is a collector choice, not an IAM restriction. Account-level billing settings can further limit access.

Use an approved temporary profile. Do not paste AWS secrets into Python, Git, the dashboard or chat. For a configured IAM Identity Center organization and AWS CLI v2, follow the wizard below. Choose **cloudgauge** as the local profile name. Use the start URL and SSO region from the account administrator.

```sh
aws configure sso
aws sso login --profile cloudgauge
```

Another approved temporary profile can be substituted throughout. If no suitable account or history is available, keep using the demo and the SDK stubs.

## 3. Set up an isolated environment

Run from the project root. On Windows PowerShell these commands avoid activation scripts.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-aws.txt
.\.venv\Scripts\python.exe collect.py --profile cloudgauge --allow-paid-api
.\.venv\Scripts\python.exe app.py --aws --open
```

For macOS or Linux use `python3 -m venv .venv` then replace the interpreter path with `.venv/bin/python`. For a cost **and** CPU import, use the next command **instead of** the billing-only collector above. Replace the illustrative ID with an approved instance ID.

```powershell
.\.venv\Scripts\python.exe collect.py --profile cloudgauge --region ap-south-1 --instances i-0123456789abcdef0 --allow-paid-api
```

Expect **AWS snapshot** in the dashboard. If the demo server is still running, stop it or use a different port. A new collector run replaces the prior local AWS snapshot. Reload the page to see it. The app never polls AWS. The optional Docker stack is isolated from private data and runs on the synthetic example only.

## 4. Verify and clean up

Compare a completed date with the same unblended cost, service grouping and billing scope in Cost Explorer. Match CPU against CloudWatch using Average, 3600 seconds, UTC and the same InstanceId. Confirm any estimated costs again later. Do not assume missing CPU is zero.

| Symptom | Next check |
|---|---|
| AccessDenied | Confirm the selected account, permission set, region restriction, billing visibility and organization rules. Avoid admin credentials. |
| No data or missing day | Wait for billing history or use the demo. Repeated import attempts can cost money. |
| Data gap | Check instance ID, region, running hours and monitoring history. |
| Expired session | Renew the approved session before deciding whether to retry. |
| Mixed currencies | Keep a single USD source or implement explicit currency handling. |

Stop the app with Ctrl+C. Keep the private database and downloads out of public folders and backups you do not control. Remove local copies when no longer needed under your data policy. Use your organization's approved sign-out procedure. The collector provisions no resources.

## Official references

- [Cost Explorer pricing](https://aws.amazon.com/aws-cost-management/aws-cost-explorer/pricing/)
- [Enabling Cost Explorer](https://docs.aws.amazon.com/cost-management/latest/userguide/ce-enable.html)
- [Cost Explorer endpoint](https://docs.aws.amazon.com/cost-management/latest/userguide/ce-api.html)
- [GetCostAndUsage](https://docs.aws.amazon.com/aws-cost-management/latest/APIReference/API_GetCostAndUsage.html)
- [CloudWatch pricing](https://aws.amazon.com/cloudwatch/pricing/)
- [EC2 metrics](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/viewing_metrics_with_cloudwatch.html)
- [GetMetricStatistics](https://docs.aws.amazon.com/AmazonCloudWatch/latest/APIReference/API_GetMetricStatistics.html)
- [CLI IAM Identity Center setup](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sso.html)
- [IAM best practices](https://docs.aws.amazon.com/IAM/latest/UserGuide/best-practices.html)
