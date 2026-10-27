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
data/datasets/rag/lpc_rules/Rules_of_the_NYC_Landmarks_Preservation_Commission.pdf
'
RULES_PDF="data/datasets/rag/lpc_rules/Rules_of_the_NYC_Landmarks_Preservation_Commission.pdf"
HOST_REPOSITORY_ROOT="${HOST_REPOSITORY_ROOT:-/repository}"

stage_pointers() {
    allow_new_rules_pointer="${1:-false}"
    for dataset in $DATASETS; do
        if [ ! -f "$HOST_REPOSITORY_ROOT/$dataset.dvc" ]; then
            if [ "$dataset" = "$RULES_PDF" ] && [ "$allow_new_rules_pointer" = "true" ]; then
                echo "Creating first DVC pointer for LPC Rules PDF"
                continue
            fi
            echo "Missing Git-owned DVC pointer: $HOST_REPOSITORY_ROOT/$dataset.dvc" >&2
            exit 2
        fi
        cp "$HOST_REPOSITORY_ROOT/$dataset.dvc" "$dataset.dvc"
    done
}

unstage_pointers() {
    for dataset in $DATASETS; do
        rm -f "$dataset.dvc"
    done
}

snapshot() {
    # The rules pointer is bootstrapped on its first successful snapshot.
    stage_pointers true
    trap unstage_pointers EXIT INT TERM
    for dataset in $DATASETS; do
        dvc add "$dataset"
    done
    dvc push
    dvc status
    for dataset in $DATASETS; do
        mkdir -p "$(dirname "$HOST_REPOSITORY_ROOT/$dataset.dvc")"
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

ingest() {
    python -m data.ingestion.run_ingestion
    python -m data.ingestion.ingest_lpc_rules
}

case "${1:-}" in
    ingest) ingest ;;
    ingest-rules) python -m data.ingestion.ingest_lpc_rules ;;
    prepare) prepare ;;
    snapshot) snapshot ;;
    status) status ;;
    refresh)
        ingest
        prepare
        snapshot
        ;;
    *)
        echo "Usage: data-command {ingest|ingest-rules|prepare|snapshot|status|refresh}" >&2
        exit 2
        ;;
esac
