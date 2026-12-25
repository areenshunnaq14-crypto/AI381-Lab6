#!/usr/bin/env bash
# Replace the OWNER placeholder with your GitHub user in the Kubernetes and Argo CD files (Lab 5).
# Usage: scripts/set-owner.sh <github-user>
set -euo pipefail
U="${1:?usage: set-owner.sh <github-user>}"
L=$(echo "$U" | tr '[:upper:]' '[:lower:]')
sed -i "s#ghcr.io/OWNER/#ghcr.io/${L}/#" deploy/base/kustomization.yaml
sed -i "s#github.com/OWNER/#github.com/${U}/#" deploy/argocd/application.yaml
grep -n "ghcr.io\|github.com" deploy/base/kustomization.yaml deploy/argocd/application.yaml
