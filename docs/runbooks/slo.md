# Availability alerts and GameDays

The gateway SLI counts successful and failed responses for valid inference requests. Client errors and budget exhaustion are excluded. A separate GameDay SLI observes availability from the load generator and includes client timeouts. Prometheus applies the same dual-window conditions to each independently.

- Fast burn pages on 14.4× over 5m/1h or 6× over 30m/6h. Check the two windows, time of first error, pod restarts, database readiness, and upstream response codes. Revert any recent image promotion if it correlates with the failures.
- Slow burn opens a ticket on 3× over 2h/24h or 1× over 6h/72h. Record baseline traffic, affected teams and the projected 30-day error-budget consumption.

The fault scripts only accept the local kind context. Install Chaos Mesh for that context:

```sh
helm upgrade --install chaos-mesh chaos-mesh --repo https://charts.chaos-mesh.org \
  --version 2.8.8 -n chaos-mesh --create-namespace --set dashboard.create=false \
  --set chaosDaemon.runtime=containerd --set chaosDaemon.socketPath=/run/containerd/containerd.sock \
  --wait --timeout 5m
scripts/gameday.sh network
scripts/gameday.sh pod
scripts/gameday.sh cpu
scripts/gameday.sh baseline linear
scripts/gameday.sh baseline exponential
```

Each run writes timestamps, k6 observations and Prometheus samples under `artifacts/`. The short-window lab uses 10 requests/s, 650 ms client timeout and limited historical samples. A mature one-hour baseline can take longer to clear the 14.4× threshold. Run experiments sequentially. Wait one hour or start on a clean Prometheus instance when independent longer-window evidence is required.

Use `python3 scripts/gameday_summary.py artifacts/gameday-...` to calculate the observed counts, alert time and recovery. Run `python3 scripts/histogram_audit.py <linear-dir> <exponential-dir>` while the paired samples are still retained in Prometheus.
