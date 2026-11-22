# Reproducible results

## Local platform

Docker Compose quick start and the two-node kind gateway passed their smoke tests on WSL2 Ubuntu. A server-side dry run rejected a pod missing the four financial attribution labels. Run `scripts/smoke.sh` and see the [production runbook](../runbooks/production.md) for the equivalent Kubernetes verification.

## External evaluations

The OpenAI quality and cost evaluation requires a dedicated API key and current EUR prices. The Infracost pricing fixture requires its own API key. See the [FinOps runbook](../runbooks/finops.md) for the exact replay. Production activation is prepared separately in the [production runbook](../runbooks/production.md).
