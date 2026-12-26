# COST.md · AI381 Churn API

Approximate list prices in USD for West Europe, rounded for teaching purposes. Re-check the Azure Pricing Calculator before quoting a number, since prices and free grants may change.

## Lab 3 and 4: Azure Container Apps (Consumption Plan, Scale to Zero)

| Item | Usage in a teaching week | Cost |
|---|---|---|
| churn-api, 0.5 vCPU / 1 GiB, about 5 active hours per week | About 9,000 vCPU-seconds and 18,000 GiB-seconds | Inside the monthly free grant (180,000 vCPU-s, 360,000 GiB-s, 2M requests) |
| Log Analytics, 30-day retention | Under 0.5 GB per month | About $1 |
| Storage account for Terraform state | A few KB | Under $0.10 |
| **Total per month** | | **About $1** |

## Lab 5: The Same Deployment on AKS (Estimate Only)

Students do not create AKS for this lab.

| Item | Choice | Approximate monthly cost |
|---|---|---:|
| Control plane | AKS Free tier (no uptime SLA) | $0 |
| Nodes | 2 × Standard_B2s (2 vCPU, 4 GiB), always on, 730 h | About $60–70 |
| Managed disks | 2 × 32 GB Standard SSD (OS) | About $5 |
| Load balancer + public IP | Standard | About $20 |
| Monitoring | Managed Prometheus + Grafana, small | About $10–20 |
| **Total per month** | | **About $95–115** |

## What This Tells Us

- A small, spiky API can cost significantly less on Container Apps with scale to zero than on an always-on AKS cluster.
- AKS becomes more suitable with many services, steady traffic, or requirements that Container Apps cannot meet (custom operators, GPUs, service mesh).
- Cluster autoscaling and spot nodes for non-critical workloads can reduce AKS costs.

## Lab 6: LLM Benchmark (Qwen 2.5 3B on Ollama CPU)

The following measurements were collected locally using `python -m llm.benchmark`.

| Where | Concurrency | Total tokens/s | Cost while running | $ per 1M tokens |
|---|---:|---:|---|---|
| Laptop (CPU, Qwen 2.5 3B) | 1 | 4.1 | Electricity only | Approximately $0 |
| Laptop (CPU, Qwen 2.5 3B) | 4 | 5.4 | Electricity only | Approximately $0 |
| Cloud size, 2 vCPU / 4 GiB | 4 | Not measured | About $0.216 per hour (estimate) | Not measured |
| Hosted API (for comparison) | N/A | N/A | Per token | Check provider pricing |

### Latency Observations

| Concurrency | Median TTFT | Worst TTFT |
|---:|---:|---:|
| 1 | 0.25 seconds | 1.02 seconds |
| 4 | 39.00 seconds | 39.77 seconds |

The benchmark shows that increasing concurrency from 1 to 4 slightly improves total throughput, but significantly increases the time to first token. This is an important performance trade-off when running an LLM on a CPU-only laptop.

### Cloud Deployment Note

The cloud-size row is an estimate, not a measured result. A cloud deployment benchmark was not performed because Azure deployment was not required for this submission, according to the instructor's guidance.

For a scale-to-zero cloud deployment, compute charges can stop while the application is idle, subject to the selected hosting service and any additional charges. The first request after scaling from zero may experience cold-start latency.

The local benchmark results are actual laptop measurements; cloud performance and cost figures are estimates only.