#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export KUBECONFIG="${KUBECONFIG:-$PWD/artifacts/kubeconfig}"
cluster=kubefinops

seed() {
    kubectl apply -f platform/gitops/namespaces.yaml
    if [[ "$1" == local ]]; then
        kubectl -n finops create secret generic finops-database \
            --from-literal=POSTGRES_PASSWORD=local-only-kubernetes \
            --from-literal=DATABASE_URL=postgresql://finops:local-only-kubernetes@postgres:5432/finops \
            --dry-run=client -o yaml | kubectl apply -f -
        kubectl -n observability create secret generic grafana-admin \
            --from-literal=password=local-only-grafana --dry-run=client -o yaml | kubectl apply -f -
    else
        kubectl -n finops get secrets finops-database ghcr -o name
        kubectl -n observability get secret grafana-admin -o name
    fi
}

argocd() {
    export TF_DATA_DIR="$PWD/artifacts/tofu-$1"
    tofu -chdir=infra/bootstrap init -input=false
    tofu -chdir=infra/bootstrap apply -auto-approve -input=false \
        -state="$PWD/artifacts/bootstrap-$1.tfstate" -var="kubeconfig=$KUBECONFIG"
}

case "${1:-}" in
    up)
        mkdir -p "$(dirname "$KUBECONFIG")"
        if ! kind get clusters | grep -Fxq "$cluster"; then
            kind create cluster --name "$cluster" --config platform/local/kind.yaml \
                --kubeconfig "$KUBECONFIG" --image kindest/node:v1.34.0 --wait 120s
        fi
        if [[ ! -s "$KUBECONFIG" ]]; then
            kind export kubeconfig --name "$cluster" --kubeconfig "$KUBECONFIG"
        fi
        kubectl config use-context "kind-$cluster"
        if [[ "$(id -u)" == 0 ]]; then
            chown --reference="$PWD" "$(dirname "$KUBECONFIG")" "$KUBECONFIG"
        fi
        docker build -t kubefinops-gateway:local .
        kind load docker-image kubefinops-gateway:local --name "$cluster"
        seed local
        kubectl apply -k platform/gitops
        revision="$(docker image inspect kubefinops-gateway:local --format '{{.Id}}')"
        helm upgrade --install gateway platform/chart -n finops -f platform/local/values.yaml \
            --set-string "imageRevision=$revision" \
            --wait --timeout 300s
        kubectl -n finops rollout status statefulset/postgres --timeout=180s
        ;;
    gitops)
        target="${2:?Expected local or production}"
        case "$target" in
            local)
                [[ "$(kubectl config current-context)" == "kind-$cluster" ]]
                ;;
            production)
                [[ "$(kubectl config current-context)" != "kind-$cluster" ]]
                grep -Eq '^image: ghcr.io/jaisato/kubefinops-chaosguard@sha256:[0-9a-f]{64}$' \
                    platform/production/values.yaml
                ;;
            *) exit 2 ;;
        esac
        mkdir -p artifacts
        seed "$target"
        argocd "$target"
        if [[ -n "${GITOPS_CREDENTIAL_DIR:-}" ]]; then
            kubectl -n argocd create secret generic kubefinops-repository \
                --from-literal=type=git \
                --from-literal=url=https://github.com/jaisato/kubefinops-chaosguard.git \
                --from-file=username="$GITOPS_CREDENTIAL_DIR/github-user" \
                --from-file=password="$GITOPS_CREDENTIAL_DIR/github-token" \
                --dry-run=client -o yaml | kubectl apply -f -
            kubectl -n argocd label secret kubefinops-repository \
                argocd.argoproj.io/secret-type=repository --overwrite
        fi
        kubectl -n argocd get secret kubefinops-repository -o name
        sed "s/__ENV__/$target/g" platform/gitops/apps.yaml.tmpl | kubectl apply -f -
        ;;
    inspect)
        kubectl -n observability wait --for=condition=Available deployment --all --timeout=480s
        kubectl -n observability get pods
        ;;
    origins)
        for service in demo grafana; do
            address="$(kubectl -n observability get service "$service" -o jsonpath='{.spec.clusterIP}')"
            curl --fail --silent --show-error --max-time 5 "http://$address:3000/api/health" >/dev/null
            printf '%s http://%s:3000\n' "$service" "$address"
        done
        ;;
    *)
        echo 'Usage: platform.sh up | gitops local | gitops production | inspect | origins' >&2
        exit 2
        ;;
esac
