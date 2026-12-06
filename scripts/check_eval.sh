#!/usr/bin/env bash
set -euo pipefail

NS="${1:-idea-validator}"
echo "Reading evaluation-job logs in ${NS}..."
kubectl logs job/evaluation-job -n "${NS}"
STATUS=$(kubectl get job evaluation-job -n "${NS}" -o jsonpath='{.status.succeeded}')
if [[ "${STATUS}" != "1" ]]; then
  echo "Evaluation job failed regression check against baseline!" >&2
  exit 1
fi
echo "Evaluation passed against baseline."
