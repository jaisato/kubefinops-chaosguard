# Production runbook

Use the existing dedicated Hetzner Ubuntu VPS with 4 vCPU, approximately 8 GB RAM and at least 25 GiB free under `/var/lib`. Leave public ingress to ports 80, 443 and 6443 closed. Restrict SSH to administrative sources and allow Cloudflare Tunnel egress. Keep encrypted backups off the VPS using an existing destination within the zero-incremental-cost budget.

## 1. Clone the repository on the VPS

The repository is public since 2026-12-05, so a plain `git clone https://github.com/jaisato/kubefinops-chaosguard.git` also works; the read-only deploy key below is the original procedure and remains valid.

Run these commands as the deployment operator. Choose an unused key path. Keep the private key on the VPS.

```sh
install -d -m 0700 ~/.ssh
ssh-keygen -t ed25519 -N '' -f ~/.ssh/kubefinops-repo -C 'kubefinops production read-only'
cat ~/.ssh/kubefinops-repo.pub
```

Register the public key in the repository under **Settings → Deploy keys → Add deploy key**. Leave **Allow write access** unchecked. On first SSH connection, compare the host key with GitHub's published fingerprints. [Deploy keys](https://github.com/jaisato/kubefinops-chaosguard/settings/keys) · [GitHub SSH key fingerprints](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/githubs-ssh-key-fingerprints)

```sh
sudo install -d -m 0750 -o "$(id -u)" -g "$(id -g)" /opt/kubefinops-chaosguard
GIT_SSH_COMMAND="ssh -i $HOME/.ssh/kubefinops-repo -o IdentitiesOnly=yes" \
  git clone ssh://git@ssh.github.com:443/jaisato/kubefinops-chaosguard.git /opt/kubefinops-chaosguard
cd /opt/kubefinops-chaosguard
git config core.sshCommand "ssh -i $HOME/.ssh/kubefinops-repo -o IdentitiesOnly=yes"
install -d -m 0700 secrets
install -m 0600 ~/.ssh/kubefinops-repo secrets/github-deploy-key
```

Use `git pull --ff-only` from this directory for later updates. Leave the checkout on `main`.

## 2. Prepare Docker and k3s

Install Docker Engine and the Compose plugin if absent. Run the preflight and check that the VPS meets the capacity and network requirements. [Docker Engine on Ubuntu](https://docs.docker.com/engine/install/ubuntu/)

```sh
sudo docker compose version
sudo bash scripts/preflight.sh
```

On a fresh VPS without k3s, install the tested version using the repository configuration. For a VPS that already runs k3s, inspect its configuration and cluster before making changes.

```sh
sudo install -d -m 0755 /etc/rancher/k3s
sudo install -m 0600 deploy/k3s-config.yaml /etc/rancher/k3s/config.yaml
curl -fsSLo /tmp/kubefinops-k3s-install.sh https://get.k3s.io
sudo env INSTALL_K3S_VERSION=v1.35.10+k3s1 sh /tmp/kubefinops-k3s-install.sh
sudo k3s kubectl wait --for=condition=Ready nodes --all --timeout=180s
```

## 3. Create secrets and deploy

Create a GitHub **personal access token (classic)** with `read:packages` for `jaisato`. This credential lets the cluster pull the private image from GHCR. Keep it in your password manager. [Create a classic GitHub token](https://github.com/settings/tokens/new) · [GHCR authentication](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry#authenticating-to-the-container-registry)

Run the following on the VPS. The first command generates PostgreSQL and Grafana credentials in Kubernetes and prompts for the GHCR token without echoing it. It preserves existing secrets. The production digest is already pinned on `main`.

```sh
sudo docker compose -f compose.prod.yaml --profile operator run --rm platform production-secrets
sudo docker compose -f compose.prod.yaml --profile operator run --rm platform gitops production
sudo k3s kubectl -n argocd wait --for=jsonpath='{.status.sync.status}'=Synced \
  application/platform application/gateway --timeout=360s
sudo k3s kubectl -n finops rollout status deployment/gateway --timeout=180s
sudo docker compose -f compose.prod.yaml --profile operator run --rm platform inspect
```

Check that both applications report `Synced` and `Healthy` with `sudo k3s kubectl -n argocd get applications`. Store the Grafana `admin` password in your password manager if you need operations dashboard access. Read it from the Kubernetes secret `observability/grafana-admin`, key `password`. Back up the OpenTofu state in `artifacts/` and the k3s configuration and data using encrypted storage.

## 4. Publish through Cloudflare Tunnel

Get the two origin URLs from the VPS.

```sh
sudo docker compose -f compose.prod.yaml --profile operator run --rm platform origins
```

1. In Cloudflare Zero Trust, create a **Self-hosted** Access application covering `ops-kubefinops.jasato.com`. Add an **Allow** policy for your administrative email addresses.
2. In **Networking → Tunnels**, create a remotely managed Cloudflare Tunnel for this project. Copy the tunnel token to a protected file on the VPS.
3. Under **Routes → Add route → Published application**, route `kubefinops.jasato.com` to the HTTP origin printed as `demo`. Route `ops-kubefinops.jasato.com` to the HTTP origin printed as `grafana`. Use the origin URLs reported by the script.
4. Install the token as UID/GID 65532 and start the tunnel. Substitute the path of your protected source file below.

```sh
sudo install -o 65532 -g 65532 -m 0400 /secure/cloudflare-token secrets/cloudflare-token
sudo docker compose -f compose.prod.yaml up -d tunnel
sudo docker compose -f compose.prod.yaml ps tunnel
```

Check that the tunnel is healthy in Cloudflare. Open the demo in a private browser session and confirm the synthetic dashboard loads. Open the operations hostname in a private browser session and confirm Access asks for authentication before Grafana. Keep Argo, gateway, Prometheus and PostgreSQL inside the cluster. Update tunnel origin addresses if either Kubernetes Service is recreated. [Create a remotely managed Tunnel](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/get-started/create-remote-tunnel/) · [Protect a self-hosted application](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/self-hosted-public-app/)

## Promote, roll back and recover

- Promote an immutable GHCR digest via `scripts/promote.sh` and a PR. Check synchronization and readiness. Revert the promotion commit through a PR to return to the previous digest, then repeat the smoke test.
- Run `scripts/database.sh backup /secure/location/finops.dump` using the target kubeconfig. Copy the archive to encrypted off-server storage. Test it with `scripts/database.sh restore-check /secure/location/finops.dump`, which restores into a fresh temporary database.
- After node loss, restore into a new database after k3s and GitOps bootstrap. Point the gateway secret at the restored database, restart the gateway and collector, run the smoke test, and verify exported row counts before opening the edge.
