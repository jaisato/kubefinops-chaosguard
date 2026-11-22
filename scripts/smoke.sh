#!/usr/bin/env bash
set -euo pipefail
url="${1:-http://127.0.0.1:48000}"
curl --fail --silent --show-error "$url/readyz"
curl --fail --silent --show-error "$url/v1/infer" -H 'Content-Type: application/json' \
    -d '{"prompt":"platform smoke test"}' | python3 -c 'import json,sys; assert json.load(sys.stdin)["model"] == "sim-light"'
curl --fail --silent --show-error "$url/metrics" | grep '^gateway_http_requests_total'
