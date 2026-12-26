# COST.md · AI381 churn API

Approximate list prices in USD for West Europe, rounded for teaching. Re-check the Azure pricing calculator before quoting a number: prices and free grants change.

## Lab 3 and 4: Azure Container Apps (consumption plan, scale to zero)

| Item | Usage in a teaching week | Cost |
|---|---|---|
| churn-api, 0.5 vCPU / 1 GiB, about 5 active hours per week | about 9,000 vCPU-seconds and 18,000 GiB-seconds | inside the monthly free grant (180,000 vCPU-s, 360,000 GiB-s, 2M requests) |
| Log Analytics, 30-day retention | under 0.5 GB per month | about $1 |
| Storage account for Terraform state | a few KB | under $0.10 |
| **Total per month** | | **about $1** |

## Lab 5: the same deployment on AKS (estimate only: students do not create AKS)

| Item | Choice | Approximate monthly cost |
|---|---|---|
| Control plane | AKS Free tier (no uptime SLA) | $0 |
| Nodes | 2 × Standard_B2s (2 vCPU, 4 GiB), always on, 730 h | about $60–70 |
| Managed disks | 2 × 32 GB Standard SSD (OS) | about $5 |
| Load balancer + public IP | Standard | about $20 |
| Monitoring | Managed Prometheus + Grafana, small | about $10–20 |
| **Total per month** | | **about $95–115** |

## What this tells us

- A small, spiky API costs about 100 times less on Container Apps with scale to zero than on an always-on AKS cluster.
- AKS starts to pay off with many services, steady traffic, or needs that Container Apps cannot meet (custom operators, GPUs, service mesh).
- The biggest saving on AKS would be the cluster autoscaler plus spot nodes for non-critical work.

## Lab 6: LLM Benchmark (Qwen 2.5 3B on Ollama CPU)

The following measurements were collected locally using `python -m llm.benchmark`.

| Where | Concurrency | Total tokens/s | Cost while running | $ per 1M tokens |
|---|---:|---:|---|---|
| Laptop (CPU, Qwen 2.5 3B) | 1 | 4.1 | Electricity only | Approximately $0 |
| Laptop (CPU, Qwen 2.5 3B) | 4 | 5.4 | Electricity only | Approximately $0 |
| Cloud size, 2 vCPU / 4 GiB | 4 | Not measured | About $0.216 per hour | Not measured |
| Hosted API (for comparison) | n/a | n/a | Per token | Check provider pricing |

### Latency observations

| Concurrency | Median TTFT | Worst TTFT |
|---:|---:|---:|
| 1 | 0.25 seconds | 1.02 seconds |
| 4 | 39.00 seconds | 39.77 seconds |

The benchmark shows that increasing concurrency from 1 to 4 slightly improves total throughput, but significantly increases the time to first token. This is an important performance trade-off on a CPU-only laptop.

The cloud-size row is an estimate, not a measured result. It should be updated after running the cloud deployment benchmark.

Scale to zero means the cloud LLM costs nothing while idle, but the first request after idle waits for a cold start. This trade-off should be considered when evaluating deployment performance.