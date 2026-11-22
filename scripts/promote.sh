#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
digest="${1:?Usage: scripts/promote.sh sha256:DIGEST}"
[[ "$digest" =~ ^sha256:[a-f0-9]{64}$ ]]
[[ -z "$(git status --porcelain)" ]]
[[ "$(git branch --show-current)" != main ]]
docker manifest inspect "ghcr.io/jaisato/kubefinops-chaosguard@$digest" >/dev/null
sed -i "s|^image: .*|image: ghcr.io/jaisato/kubefinops-chaosguard@$digest|" \
    platform/production/values.yaml
git diff --check
git diff -- platform/production/values.yaml
