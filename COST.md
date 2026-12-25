# COST.md · AI381 churn API (starter example)

Approximate list prices in USD for West Europe, rounded for teaching. Re-check the Azure pricing
calculator before you quote a number: prices and free grants change.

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

## Lab 6: the LLM (Qwen on Ollama; the cloud size is qwen2.5:3b on CPU)

Fill this table from `python -m llm.benchmark` (laptop, your model on CPU or GPU) and the cloud-size run
(the `llm-deploy` workflow summary on Azure, or the benchmark against port 8003 on your laptop).

| Where | Concurrency | Total tokens/s | Cost while running | $ per 1M tokens |
|---|---|---|---|---|
| Laptop (write your model, CPU or GPU) | 4 | measured | electricity only | about 0 |
| Cloud size, 2 vCPU / 4 GiB (Container Apps, or your laptop) | 4 | measured | about $0.216 per hour | 0.216 / (tokens per second × 3600) × 1,000,000 |
| Hosted API (for comparison) | n/a | n/a | per token | from the provider's price page |

Scale to zero means the cloud LLM costs nothing while idle, but the first request after idle waits
for a cold start (minutes for a large image): that trade-off belongs in your reflection.
