#!/usr/bin/env bash
set -euo pipefail
export KUBECONFIG="${KUBECONFIG:-$PWD/artifacts/kubeconfig}"
trace="$(python3 -c 'from uuid import uuid4; print(uuid4().hex)')"
port=48007
kubectl -n finops port-forward service/gateway "$port:8000" >/dev/null 2>&1 &
forward=$!
trap 'kill "$forward" 2>/dev/null || true' EXIT
export port
timeout 30 bash -c 'until curl -fsS "http://127.0.0.1:$port/readyz" >/dev/null 2>&1; do sleep 1; done'
curl -fsS "http://127.0.0.1:$port/v1/infer" -H 'Content-Type: application/json' \
    -H "traceparent: 00-$trace-0123456789abcdef-01" -d '{"prompt":"telemetry verification"}' >/dev/null

proxy=/api/v1/namespaces/observability/services
export trace proxy
timeout 45 bash -c 'until kubectl get --raw "$proxy/http:tempo:tcp-3200/proxy/api/traces/$trace" >/dev/null 2>&1; do sleep 2; done'
timeout 45 bash -c 'until kubectl get --raw "$proxy/http:loki:tcp-3100/proxy/loki/api/v1/query_range?query=%7Bservice_name%3D%22gateway%22%7D" | grep -q "Inference completed"; do sleep 2; done'
kubectl get --raw "$proxy/http:demo:tcp-3000/proxy/api/datasources" \
    | python3 -c 'import json,sys; assert [x["uid"] for x in json.load(sys.stdin)] == ["synthetic"]'
printf '%s\n' 'Verified gateway traces, logs and synthetic-only Grafana datasource'
