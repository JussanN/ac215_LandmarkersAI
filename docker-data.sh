#!/bin/sh
# Start an authenticated, FUSE-mounted one-off data job from the repository root.
set -eu

command="${1:-}"
case "$command" in
    shell|ingest|prepare|snapshot|status|refresh) ;;
    *)
        echo "Usage: sh docker-data.sh {shell|ingest|prepare|snapshot|status|refresh}" >&2
        exit 2
        ;;
esac

credentials="../secrets/data-service-account.json"
if [ ! -r "$credentials" ]; then
    echo "Expected readable GCS service-account key at $credentials" >&2
    exit 2
fi

if [ "$command" = shell ]; then
    exec docker compose -f compose.data.yaml run --rm --build runner /bin/sh
fi
exec docker compose -f compose.data.yaml run --rm --build runner data-command "$command"
