# AI381 Lab 6 starter · a working Lab 5 stack

Need an Azure account, or trouble creating one? See the page "Getting Azure access for the labs" on e-learning.

Dr. Tariq Al-Omari · AI381 Machine Learning Operations · JUST · Fall 2026/27

Use this only if your own Lab 5 stack is not working. It contains a complete Lab 5 solution for the churn
model: the service with `/metrics`, Kubernetes manifests in `deploy/` (probes, HPA, Gateway API, Argo CD),
Prometheus rules with an SLO, a Grafana dashboard, a k6 load test, an Evidently drift report, the Terraform
from Lab 4 and `COST.md`. The full Lab 6 instructions, checkpoints and rubric are on e-learning.
If you use this starter, say so in your video.

## Also included for Lab 6
- `llm/docs/`: a small bilingual (English and Arabic) document set for your RAG agent: plans, retention
  policy, support, cancellation and privacy
- `llm/eval/golden.example.jsonl`: three example golden-set lines showing the format. Your golden set needs
  at least 20 questions, 5 of them in Arabic

## Files that help you in Lab 6 (read their comments first)
| File | What it is |
|---|---|
| `llm/choose_model.py` | Checks your laptop (NVIDIA GPU, Apple Silicon or CPU only) and picks the model: qwen3:4b-instruct (GPU) or qwen2.5:3b (CPU) |
| `llm/docker-compose.yml`, `llm/docker-compose.gpu.yml` | Serves the model with Ollama (CPU, or your NVIDIA GPU), behind the gateway on port 8001 |
| `llm/gateway.py` | A small LLM gateway: forwards to the model server and counts tokens and latency on `/metrics` |
| `llm/benchmark.py` | Time to first token and tokens per second at concurrency 1 and 4, and cost per million tokens |
| `llm/Dockerfile`, `.github/workflows/llm-deploy.yml` | The LLM as one container (Ollama, qwen2.5:3b), deployed to Azure Container Apps (Part 2, Option A) |
| `llm/Dockerfile.vllm` | Optional: the same with vLLM, for laptops with about 8 GB free for Docker (too big for the cloud size) |
| `.github/workflows/llm-image.yml` | Builds the same container and pushes it to GHCR, no cloud account (Part 2, Option B: you run it on your laptop at the cloud size) |
| `llm/retrieval.py`, `llm/agent.py` | The RAG agent and its tool `predict_churn` (your ML API), with MLflow tracing |
| `llm/eval/run_eval.py`, `.github/workflows/llm-eval.yml` | The evaluation gate; you write `llm/eval/golden.jsonl` |
| `llm/guardrails.py`, `llm/tests/` | The guardrails and their tests (you add three injection patterns); tests run with `python -m pytest` |
| `monitoring/values-llm.yaml` | Lets Prometheus scrape the gateway for the token and latency panels |
| `requirements-llm.txt` | The extra packages: `pip install -r requirements-dev.txt -r requirements-llm.txt` |

## What Lab 6 adds (your work)
- A small LLM chosen for your hardware (CPU or GPU) and served with Ollama behind a gateway, benchmarked at concurrency 1 and 4
- The LLM packaged by GitHub Actions and run at the cloud size, on Azure Container Apps (Option A) or on your laptop (Option B); cost per million tokens
- A RAG agent over `llm/docs/` with one tool: this service's `/predict`
- MLflow tracing with token counts; an evaluation gate in CI; two guardrails; token and latency panels

## Run the Lab 5 stack
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt -r requirements-mlops.txt
python -m src.train.train && pytest -q
bash scripts/minikube-up.sh      # minikube, Gateway, Prometheus, Grafana, Argo CD (15–20 minutes)
```
Before using `deploy/` and `infra/`, replace the `OWNER` placeholder with your GitHub user
(`bash scripts/set-owner.sh <github-user>`).
