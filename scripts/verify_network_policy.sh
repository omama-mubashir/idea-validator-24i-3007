#!/usr/bin/env bash
set -euo pipefail

NS="${1:-idea-validator}"
echo "=== Testing NetworkPolicy: non-M5 pod (verdict) MUST fail external egress ==="
kubectl exec -n "${NS}" deploy/verdict -- python -c "
import urllib.request
try:
    urllib.request.urlopen('https://hacker-news.firebaseio.com/v0/topstories.json', timeout=4)
    raise SystemExit('ERROR: non-M5 pod reached internet!')
except Exception as exc:
    print('BLOCKED as expected:', exc)
"

echo "=== Testing NetworkPolicy: M5 pod (tools) MUST succeed external egress ==="
kubectl exec -n "${NS}" deploy/tools -- python -c "
import urllib.request
r = urllib.request.urlopen('https://hacker-news.firebaseio.com/v0/topstories.json', timeout=8)
print('ALLOWED as expected, status:', r.status)
"
