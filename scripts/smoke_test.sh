#!/usr/bin/env bash
set -euo pipefail

NS="${1:-idea-validator}"
echo "Checking pods in namespace ${NS}..."
kubectl get pods -n "${NS}"

kubectl port-forward -n "${NS}" svc/gateway 18000:8000 >/tmp/pf_gw.log 2>&1 &
PF_PID=$!
trap 'kill ${PF_PID} >/dev/null 2>&1 || true' EXIT
sleep 3

curl -fsS http://127.0.0.1:18000/health
curl -fsS http://127.0.0.1:18000/ready
echo ""
echo "Smoke test passed!"
