#!/bin/sh
# Start an authenticated, FUSE-mounted one-off data job from the repository root.
set -eu

command="${1:-}"
case "$command" in
    shell|ingest|ingest-rules|prepare|snapshot|status|refresh) ;;
    *)
        echo "Usage: sh docker-data.sh {shell|ingest|ingest-rules|prepare|snapshot|status|refresh}" >&2
        exit 2
        ;;
esac

credentials="$HOME/.config/gcloud/application_default_credentials.json"
if [ ! -r "$credentials" ]; then
    echo "No user Application Default Credentials found at $credentials" >&2
    echo "Run: gcloud auth application-default login" >&2
    exit 2
fi

if [ "$command" = shell ]; then
    exec docker compose --profile data-refresh run --rm --build runner /bin/sh
fi
exec docker compose --profile data-refresh run --rm --build runner data-command "$command"
