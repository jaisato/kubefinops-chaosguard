#!/usr/bin/env bash
set -euo pipefail
. /etc/os-release
[[ "$ID" == ubuntu ]] || { echo 'Ubuntu is the supported VPS OS' >&2; exit 1; }
case "$(uname -m)" in x86_64|aarch64) ;; *) exit 1 ;; esac
[[ "$(nproc)" -ge 4 ]]
awk '/MemTotal:/ {ok=($2>=7600000)} END {exit !ok}' /proc/meminfo
df -Pk /var/lib | awk 'NR==2 {exit !($4>=26214400)}'
docker compose version
if ! command -v k3s >/dev/null && ss -H -lnt 'sport = :6443' | grep -q .; then
    echo 'Port 6443 is already in use' >&2
    exit 1
fi
if ip -4 route show | grep -Eq '^10\.4[23]\.' && ! command -v k3s >/dev/null; then
    echo 'Default k3s CIDRs overlap existing routes' >&2
    exit 1
fi
printf '%s\n' 'Preflight passed. Confirm firewall and backup policy before activation.'
