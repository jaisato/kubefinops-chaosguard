# Reproducible results

Measured on 22 November 2026 in WSL2 with a two-node kind cluster. The quick-start gateway worked in native Compose. Kubernetes admitted the Golden Path workloads and rejected an unlabeled test pod. An inference sent through the service produced a trace in Tempo, a correlated log in Loki and request metrics in Prometheus. The Grafana demo exposed only its synthetic datasource. PostgreSQL restored 988 inference events from a local backup into a fresh temporary database. The application tests reached **96.55% line coverage and 91.25% branch coverage**.

Argo CD reconciled both platform applications from the private repository. The isolated gateway deployed a candidate image and rolled back after a Git revert. The gateway smoke and telemetry checks passed after each rollout.

On isolated k3s 1.35.10, the production overlay passed the gateway smoke and telemetry checks using a locally built image. Both Grafana origins responded from the k3s node network, the same network used by the Compose tunnel. A disposable invalid token confirmed that cloudflared could read the restricted token file and rejected its contents.

## FinOps

The [Hetzner evidence PR](https://github.com/jaisato/kubefinops-chaosguard/pull/1) proposed an additional IPv4. The required check priced the monthly delta at **EUR +0.60** and GitHub blocked the merge. A live OpenCost import stored 39 unique pod allocations for a ten-minute window, with six tagged to the platform team. Reimporting the same window preserved the row count. A separate Compose replay with 48 requests per variant measured simulated inference cost of **EUR 0.59367 → 0.55792** per 1,000 requests when eligible requests moved to the light model, with 48/48 expected simulated responses in both variants. On 3 December the live [Infracost check](https://github.com/jaisato/kubefinops-chaosguard/actions/runs/47192321711/job/144560877449) estimated **EUR 65.21/month** for the AWS fixture. The required check rejected the evidence PR because the estimate exceeded its EUR 10/month limit. The [FinOps runbook](../runbooks/finops.md) records the evaluation commands and spending limits.

### Live OpenAI evaluation

The evaluation on 3 December 2026 sent 24 fixed-answer cases per variant through the local gateway to OpenAI. The baseline used GPT-4.1 on every case. The optimized variant routed 16 simple cases to GPT-4.1 mini and used GPT-4.1 for the remaining 8.

| Variant | Correct | Requests with cached input | Estimated EUR per 1,000 requests |
| --- | ---: | ---: | ---: |
| Baseline | 24/24 | 21/24 | 2.577 |
| Optimized | 24/24 | 22/24 | 1.011 |

The estimate fell by **60.8%** with the same accuracy on this corpus. The local ledger recorded 48 successful calls and **EUR 0.086114** of total estimated cost, calculated from actual token usage and the configured conservative rates. Billing reconciliation is separate. The [FinOps runbook](../runbooks/finops.md) contains the reproduction steps.

### Gateway resource sizing

On 30 November 2026, two single-replica variants ran in an isolated kind namespace with simulated inference. Each handled 1,101 requests with zero errors and zero dropped iterations. Both used the same image and limits. The k6 runs sent 10 requests/s per variant for 110 seconds and allowed 650 ms per request.

| Variant | Requested CPU and RAM | Observed p95 | Peak working set | Estimated reservation per replica-hour |
| --- | --- | ---: | ---: | ---: |
| Baseline | 50m, 96 MiB | 85.53 ms | 61.45 MiB | USD 0.001978 |
| Candidate | 35m, 80 MiB | 79.93 ms | 61.45 MiB | USD 0.001437 |

The candidate's request-based estimate was **27.3% lower**. The calculation weights requested cores and GiB by the worker's OpenCost rates, USD 0.031611 per core-hour and USD 0.004237 per GiB-hour. These figures measure a local sizing candidate and its estimated reservation cost. Production billing and behavior under sustained load remain to be verified.

## GameDay

All three Chaos Mesh experiments reported successful injection. Each ran with k6 at 10 requests per second and a 650 ms client deadline.

| Experiment | Requests | Client errors | Client p95 | Fast-burn alert | Recovery |
| --- | ---: | ---: | ---: | ---: | ---: |
| 800 ms network delay | 951 | 358 | 650.402 ms | 22.8 s | 36.9 s |
| Kill one gateway pod | 950 | 0 | 12.857 ms | — | Other replica served requests |
| Stress gateway CPU | 950 | 0 | 36.292 ms | — | Service remained available |

The 22.8 s interval starts at fault submission. Recovery measures the time from the first client failure to the first success after the final failure. The network test exceeded the 99.5% allowance over its isolated sample. At the same 10 requests/s sustained across 30 days, a single incident with 358 failed requests would consume 0.28% of that period's theoretical error budget. The monthly figure is a projection.

## OTLP histogram and cardinality audit

We ran the same baseline load in separate passes with k6 2.4.0 and compared each Prometheus p95 with the raw request timings from that pass. Raw p95 varied between runs, so each error uses its own sample.

| Aggregation | Reference p95 | Prometheus p95 | Absolute error | Prometheus series |
| --- | ---: | ---: | ---: | ---: |
| Explicit buckets | 11.460 ms | 17.891 ms | 6.431 ms | 16 |
| Exponential | 25.958 ms | 26.094 ms | 0.136 ms | 1 |

Prometheus retained one series for the cardinality probe and no request, user, order or URL labels on that series. Use the [SLO runbook](../runbooks/slo.md) to repeat the experiments and regenerate the readings from the raw outputs.
