#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export KUBECONFIG="${KUBECONFIG:-$PWD/artifacts/kubeconfig}"
[[ "$(kubectl config current-context)" == kind-kubefinops ]] || {
    echo 'Experiments are restricted to the isolated kind-kubefinops context' >&2
    exit 1
}
experiment="${1:?Usage: scripts/gameday.sh network|pod|cpu|baseline [exponential|linear]}"
case "$experiment" in network|pod|cpu|baseline) ;; *) exit 2 ;; esac
mode="${2:-exponential}"
case "$mode" in
    exponential) histogram=base2_exponential_bucket_histogram ;;
    linear) histogram=explicit_bucket_histogram ;;
    *) exit 2 ;;
esac
out="artifacts/gameday-$experiment-$mode-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$out"
load="gameday-$experiment-$mode"
run="$load-$(date -u +%H%M%S)"
prom_port=49090
kubectl -n observability port-forward svc/prometheus "$prom_port:9090" > "$out/prometheus.log" 2>&1 &
forward=$!
prom="http://127.0.0.1:$prom_port"
k() { kubectl -n finops "$@"; }

cleanup() {
    kill "$forward" 2>/dev/null || true
    if [[ "$experiment" != baseline ]]; then
        k delete -f "platform/chaos/$experiment.yaml" --ignore-not-found --wait=false >/dev/null
    fi
    k delete pod "$load" --ignore-not-found --wait=false >/dev/null
    k delete configmap "$load" --ignore-not-found >/dev/null
}
trap cleanup EXIT
k create configmap "$load" --from-file=load.js=platform/chaos/load.js
cat <<MANIFEST | k apply -f -
apiVersion: v1
kind: Pod
metadata:
  name: $load
  labels: {team: platform, service: load, env: local, ai_workload_type: testing}
spec:
  automountServiceAccountToken: false
  restartPolicy: Never
  activeDeadlineSeconds: 180
  containers:
    - name: k6
      image: grafana/k6:2.4.0
      args: [run, --log-format, json, --out, opentelemetry, /work/load.js]
      env:
        - {name: K6_OTEL_EXPORTER_PROTOCOL, value: http/protobuf}
        - {name: K6_OTEL_HTTP_EXPORTER_ENDPOINT, value: 'otel.observability:4318'}
        - {name: K6_OTEL_HTTP_EXPORTER_INSECURE, value: 'true'}
        - {name: K6_OTEL_EXPORT_INTERVAL, value: '5s'}
        - {name: K6_OTEL_METRIC_PREFIX, value: 'gameday_'}
        - {name: K6_OTEL_SERVICE_NAME, value: '$run'}
        - {name: OTEL_EXPORTER_OTLP_METRICS_DEFAULT_HISTOGRAM_AGGREGATION, value: $histogram}
      resources:
        requests: {cpu: 100m, memory: 128Mi}
        limits: {cpu: 500m, memory: 256Mi}
      volumeMounts: [{name: script, mountPath: /work, readOnly: true}]
  volumes: [{name: script, configMap: {name: $load}}]
MANIFEST
k wait --for=condition=Ready "pod/$load" --timeout=120s
if [[ "$experiment" != baseline ]]; then
    sleep 20
    date -u +%s%3N > "$out/injected-ms"
    k apply -f "platform/chaos/$experiment.yaml"
    sleep 10
    k get -f "platform/chaos/$experiment.yaml" -o json > "$out/chaos.json"
fi
k wait --for=jsonpath='{.status.phase}'=Succeeded "pod/$load" --timeout=150s
k logs "$load" > "$out/k6.log"
last="$(date -u +%s)"
first="$((last - 120))"
for metric in "ALERTS{sli=\"gameday\",run=\"$run\"}" \
    "gameday_slo_requests_total{job=\"$run\"}" \
    "gameday_http_req_duration_milliseconds{job=\"$run\"}" \
    "gameday_http_req_duration_milliseconds_bucket{job=\"$run\"}" \
    "gameday_cardinality_probe{job=\"$run\"}"; do
    file="${metric%%\{*}"
    curl --fail --silent --show-error --get "$prom/api/v1/query_range" \
        --data-urlencode "query=$metric" --data-urlencode "start=$first" \
        --data-urlencode "end=$last" --data-urlencode 'step=5s' > "$out/$file.json"
done
k get pods -o wide > "$out/pods.txt"
echo "$out"
