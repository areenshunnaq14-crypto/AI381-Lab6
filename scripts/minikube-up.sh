#!/usr/bin/env bash
# Lab 5: build the whole demo platform on minikube (about 15-20 minutes the first time: do it before class).
# Needs: minikube, kubectl, helm. Usage: scripts/minikube-up.sh
set -euo pipefail
minikube start --driver=docker --cpus=4 --memory=6g --addons=metrics-server

# Gateway API + Envoy Gateway (the successor to the retired ingress-nginx)
helm upgrade --install eg oci://docker.io/envoyproxy/gateway-helm --version v1.9.2 \
  -n envoy-gateway-system --create-namespace --wait
kubectl apply -f deploy/platform/gatewayclass.yaml

# Prometheus + Grafana (kube-prometheus-stack)
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts >/dev/null
helm repo update >/dev/null
helm upgrade --install monitoring prometheus-community/kube-prometheus-stack \
  -n monitoring --create-namespace -f monitoring/values.yaml --wait
kubectl apply -f monitoring/dashboard-configmap.yaml

# Argo CD, then hand the app over to GitOps
kubectl create namespace argocd --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -n argocd --server-side --force-conflicts \
  -f https://raw.githubusercontent.com/argoproj/argo-cd/v3.5.4/manifests/install.yaml
kubectl -n argocd rollout status deploy/argocd-server --timeout=300s
kubectl apply -f deploy/argocd/application.yaml
sleep 20
kubectl apply -f monitoring/slo-rules.yaml   # after Argo CD has created the churn namespace

echo
echo "Argo CD password: $(kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' | base64 -d)"
echo "Argo CD:  kubectl -n argocd port-forward svc/argocd-server 8443:443   -> https://localhost:8443 (admin)"
echo "Grafana:  kubectl -n monitoring port-forward svc/monitoring-grafana 3000:80 -> http://localhost:3000 (admin / change-me-in-class)"
echo "API:      kubectl -n churn port-forward svc/churn-api 8080:80 -> http://localhost:8080/health"
