# Production runbook

Target the existing dedicated Hetzner Ubuntu VPS. The initial capacity gate is 4 vCPU, approximately 8 GB of RAM and 25 GiB free disk. The Kubernetes state lives on that node. Keep encrypted backups off the VPS using an existing destination within the zero-incremental-cost budget.

## Bootstrap

1. Run `scripts/preflight.sh` on the VPS. Record available resources and CIDR overlap, keep SSH restricted to administrative sources, and deny public ingress to 6443, 80 and 443. Permit Cloudflare Tunnel egress.
2. Install Docker Engine with the Compose plugin. Copy `deploy/k3s-config.yaml` to `/etc/rancher/k3s/config.yaml` as root. Install k3s with `INSTALL_K3S_VERSION=v1.35.10+k3s1` using the upstream installer. Confirm the node is Ready. Save an encrypted copy of the kubeconfig and k3s state as part of normal VPS operations.
3. Clone the private repository and create the namespaces with `sudo k3s kubectl apply -f platform/gitops/namespaces.yaml`. Generate a random URL-safe database password, DSN and Grafana admin password in mode-0600 files on the VPS. Create namespace secrets `finops/finops-database` with keys `POSTGRES_PASSWORD` and `DATABASE_URL`, and `observability/grafana-admin` with key `password`, using `kubectl create secret generic --from-file`. The DSN uses `postgres.finops.svc:5432/finops`.
4. Provision `finops/ghcr` as a Docker config secret backed by a GitHub classic token limited to `read:packages`. Use a separate read-only GitHub credential restricted to this repository for Argo, and store its username and token on the VPS as `secrets/github-user` and `secrets/github-token`. You can instead use a read-only deploy key saved as `secrets/github-deploy-key`. The Compose operator container consumes these files and the local kubeconfig. Restrict directory and file access to the operator.
5. Select a digest from a successful Release workflow, authenticate Docker to GHCR, and run `scripts/promote.sh sha256:DIGEST` on a clean feature branch. Review and merge its PR. On the VPS, check out the merged revision and run `docker compose -f compose.prod.yaml --profile operator run --rm platform gitops production`. Back up the OpenTofu state under `artifacts/` alongside the infrastructure records.
6. Wait for Argo applications `platform` and `gateway` to be Synced and Healthy. Verify `kubectl -n finops rollout status deployment/gateway`, port-forward the gateway for a smoke test, and check the Grafana and OpenCost dashboards.

## Cloudflare edge

Run `docker compose -f compose.prod.yaml --profile operator run --rm platform origins` on the VPS. In a remotely managed Cloudflare Tunnel, route `kubefinops.jasato.com` to the reported demo origin. Set a Cloudflare Access allowlist for `ops-kubefinops.jasato.com` before routing it to the operations origin. Install it with `sudo install -o 65532 -g 65532 -m 0400 /secure/cloudflare-token secrets/cloudflare-token` and launch `docker compose -f compose.prod.yaml up -d tunnel`.

Check the public dashboard and synthetic datasource anonymously. Check that operations requires both Access and Grafana authentication. Keep Argo, gateway, Prometheus and PostgreSQL reachable only through operator-controlled cluster access. Update the tunnel's origin addresses if either Kubernetes Service is recreated.

## Promote, roll back and recover

- Promote the immutable GHCR digest via PR and check Argo synchronization and readiness. Revert the promotion commit through a PR to return to the previous digest. Run the smoke test after reconciliation.
- Run `scripts/database.sh backup /secure/location/finops.dump` using the target kubeconfig. Copy the archive to the encrypted backup destination. Test it with `scripts/database.sh restore-check /secure/location/finops.dump`, which restores into a fresh temporary database.
- For recovery after node loss, restore into a new database after k3s and GitOps bootstrap. Point the gateway secret at the restored database, restart the gateway and collector, run the smoke test, and verify exported row counts before opening the edge.
