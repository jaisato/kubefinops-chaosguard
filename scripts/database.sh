#!/usr/bin/env bash
set -euo pipefail
umask 077
k() { kubectl -n finops exec -i statefulset/postgres -- "$@"; }
case "${1:-}" in
    backup)
        output="${2:?Provide the output archive path}"
        temp="$(mktemp "${output}.XXXXXX")"
        trap 'rm -f "$temp"' EXIT
        k pg_dump -U finops -Fc finops > "$temp"
        mv -n "$temp" "$output"
        ;;
    restore-check)
        archive="${2:?Provide an archive path}"
        database="restore_check_${RANDOM}_${RANDOM}"
        k createdb -U finops "$database"
        trap 'k dropdb -U finops "$database"' EXIT
        k pg_restore -U finops --exit-on-error --single-transaction -d "$database" < "$archive"
        k psql -X -v ON_ERROR_STOP=1 -U finops -d "$database" \
            -c 'SELECT count(*) AS usage_rows FROM inference_usage;' \
            -c 'SELECT count(*) AS allocation_rows FROM allocations;'
        ;;
    *) echo 'Usage: database.sh backup|restore-check ARCHIVE' >&2; exit 2 ;;
esac
