#!/bin/sh
# Run the explicit data-release commands after gcs-entrypoint has mounted GCS.
set -eu

DATASETS='
data/datasets/raw/lpc_permits.csv
data/datasets/raw/lpc_buildings.csv
data/datasets/prepared/lpc_permits.csv
data/datasets/prepared/lpc_buildings.csv
data/datasets/modeling/train.csv
data/datasets/modeling/validation.csv
data/datasets/modeling/test.csv
'
HOST_REPOSITORY_ROOT="${HOST_REPOSITORY_ROOT:-/repository}"

require_host_pointers() {
    for dataset in $DATASETS; do
        if [ ! -f "$HOST_REPOSITORY_ROOT/$dataset.dvc" ]; then
            echo "Missing Git-owned DVC pointer: $HOST_REPOSITORY_ROOT/$dataset.dvc" >&2
            exit 2
        fi
    done
}

stage_pointers() {
    require_host_pointers
    for dataset in $DATASETS; do
        cp "$HOST_REPOSITORY_ROOT/$dataset.dvc" "$dataset.dvc"
    done
}

unstage_pointers() {
    for dataset in $DATASETS; do
        rm -f "$dataset.dvc"
    done
}

snapshot() {
    stage_pointers
    trap unstage_pointers EXIT INT TERM
    for dataset in $DATASETS; do
        dvc add "$dataset"
    done
    dvc push
    dvc status
    for dataset in $DATASETS; do
        cp "$dataset.dvc" "$HOST_REPOSITORY_ROOT/$dataset.dvc"
    done
    echo "Snapshot complete. Create the release in Git:"
    echo "  git add .dvc/config data/datasets"
    echo "  git commit -m \"Refresh LPC dataset snapshot\""
    echo "  git tag -a data-YYYY-MM-DD -m \"LPC dataset snapshot\""
    echo "  git push --follow-tags"
}

status() {
    stage_pointers
    trap unstage_pointers EXIT INT TERM
    dvc status
}

prepare() {
    python -m data.preparation.prepare_permits
    python -m data.preparation.prepare_buildings
    python -m data.preparation.build_model_dataset
}

case "${1:-}" in
    ingest) python -m data.ingestion.run_ingestion ;;
    prepare) prepare ;;
    snapshot) snapshot ;;
    status) status ;;
    refresh)
        python -m data.ingestion.run_ingestion
        prepare
        snapshot
        ;;
    *)
        echo "Usage: data-command {ingest|prepare|snapshot|status|refresh}" >&2
        exit 2
        ;;
esac
