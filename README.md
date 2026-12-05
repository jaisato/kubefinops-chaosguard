# KubeFinOps & ChaosGuard

A GitOps developer platform for attributing Kubernetes and AI spending, exercising SLOs under failure, and demonstrating the economics of inference. It implements the KubeFinOps & ChaosGuard brief from the software employability portfolio.

## Run on WSL2 Ubuntu

Use the Linux filesystem, Docker Engine and the Docker Compose plugin inside Ubuntu.

```sh
docker compose up --build --wait
scripts/smoke.sh
curl -fsS http://localhost:48000/v1/infer \
  -H 'Content-Type: application/json' -d '{"prompt":"Show a cost event"}'
```

The quick start runs PostgreSQL and the simulated gateway. It binds to loopback. The platform entry point runs a two-node kind cluster with the same gateway image, OpenCost, Prometheus, Loki, Tempo, Grafana and OpenTelemetry.

```sh
docker compose --profile platform run --rm platform up
docker compose --profile platform run --rm platform inspect
export KUBECONFIG="$PWD/artifacts/kubeconfig"
kubectl -n finops port-forward svc/gateway 48001:8000
```

Use another terminal to run `scripts/smoke.sh http://localhost:48001`. Port-forward `svc/demo` or `svc/grafana` from the `observability` namespace for the curated or operational dashboard. The local operations login is `admin` / `local-only-grafana`. To enable local GitOps, set up a read-only repository deploy key at `secrets/github-deploy-key` with mode 0600 and run:

```sh
docker compose --profile platform run --rm platform gitops local
kubectl -n argocd get applications
```

The SSH option uses GitHub's port 443 endpoint. See the production runbook for HTTPS credentials and image promotion.

| Interface | Input and output |
| --- | --- |
| `POST /v1/infer` | JSON `prompt` and optional `complexity` (`simple` or `complex`). Returns model, answer, usage and estimated micro-euros. An optional UUID `Idempotency-Key` rejects repeated attempts with 409. |
| `GET /v1/costs` | `start` and `end` ISO-8601 timestamps with offsets and a window up to 31 days. Returns totals and unit economics by team. |
| `GET /v1/focus.csv` | Same time window. Returns the FOCUS-derived usage profile, source, attribution and token breakdown. |
| `GET /metrics` | Prometheus counters and rolling one-day unit economics. |
| `GET /healthz`, `GET /readyz` | Process health and database readiness. |

Price catalog values are EUR per million tokens. OpenCost estimates model Kubernetes resource allocations. The workload collector uses an explicit USD-to-EUR rate. OpenAI reconciliation retains the maximum allocation for timeouts and other uncertain provider outcomes. Reports keep these outcomes distinct from completed measured events.

## Tests

```sh
docker compose up -d --wait db
docker compose exec -T db createdb -U finops finops_test
mkdir -p artifacts
uv run --locked coverage run -m pytest
uv run --locked coverage json -o artifacts/coverage.json
uv run --locked python scripts/coverage_gate.py
```

The database creation step is needed once. Tests refuse to truncate databases whose names lack the `_test` suffix. CI checks both line and branch coverage against 90%, renders Helm and OpenTofu, runs Prometheus rule tests, and checks the gateway and admission policy in kind.

## Runbooks and results

- [Production and recovery](docs/runbooks/production.md)
- [SLO alerts and chaos experiments](docs/runbooks/slo.md)
- [FinOps, OpenAI evaluation and PR budget](docs/runbooks/finops.md)
- [Measured results](docs/reports/results.md)
- [Architecture decisions](docs/adr/)

## License

[MIT](LICENSE).
