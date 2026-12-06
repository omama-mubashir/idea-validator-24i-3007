#!/usr/bin/env bash
set -euo pipefail

TAG="${1:?Usage: push_images.sh <tag> [registry]}"
REGISTRY="${2:-localhost:5000/idea-validator}"

SERVICES=(gateway ui profile orchestrator tools scouts kb analyst ideation validators scorer verdict critic agentops)
for svc in "${SERVICES[@]}"; do
  echo "Pushing ${REGISTRY}/${svc}:${TAG}..."
  docker push "${REGISTRY}/${svc}:${TAG}"
done
