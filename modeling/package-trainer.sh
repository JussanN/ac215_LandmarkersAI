#!/bin/sh
# Build and publish the self-contained Vertex trainer archive.
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
REPOSITORY_ROOT=$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)
cd "$SCRIPT_DIR"

TRAINER_PACKAGE_URI="${TRAINER_PACKAGE_URI:-${GCS_BUCKET_URI:-}}"
: "${TRAINER_PACKAGE_URI:?Set TRAINER_PACKAGE_URI to the complete GCS trainer archive URI}"

case "$TRAINER_PACKAGE_URI" in
    gs://*) ;;
    *) echo "TRAINER_PACKAGE_URI must start with gs://" >&2; exit 2 ;;
esac

case "$TRAINER_PACKAGE_URI" in
    */) TRAINER_PACKAGE_URI="${TRAINER_PACKAGE_URI}trainer.tar.gz" ;;
    *.tar.gz) ;;
    *) TRAINER_PACKAGE_URI="${TRAINER_PACKAGE_URI}/trainer.tar.gz" ;;
esac

BUILD_DIR=$(mktemp -d "${TMPDIR:-/tmp}/landmarkers-trainer.XXXXXX")
trap 'rm -rf "$BUILD_DIR"' EXIT HUP INT TERM
PACKAGE_ROOT="$BUILD_DIR/package"

mkdir -p \
    "$PACKAGE_ROOT/trainer" \
    "$PACKAGE_ROOT/modeling/training" \
    "$PACKAGE_ROOT/data"

cp "$SCRIPT_DIR/package/setup.py" "$PACKAGE_ROOT/setup.py"
cp "$SCRIPT_DIR/package/trainer/__init__.py" "$PACKAGE_ROOT/trainer/__init__.py"
cp "$SCRIPT_DIR/package/trainer/task.py" "$PACKAGE_ROOT/trainer/task.py"

# Copy the model implementation and its package configuration.
cp "$SCRIPT_DIR"/*.py "$SCRIPT_DIR"/*.json "$PACKAGE_ROOT/modeling/"
cp "$SCRIPT_DIR/training/__init__.py" "$PACKAGE_ROOT/modeling/training/__init__.py"
cp "$SCRIPT_DIR/training/service.py" "$PACKAGE_ROOT/modeling/training/service.py"
cp "$REPOSITORY_ROOT/modeling/__init__.py" "$PACKAGE_ROOT/modeling/__init__.py"

# Copy normalization and preparation modules required by the model code.
cp -R "$REPOSITORY_ROOT/data/normalization" "$PACKAGE_ROOT/data/normalization"
cp -R "$REPOSITORY_ROOT/data/preparation" "$PACKAGE_ROOT/data/preparation"
cp "$REPOSITORY_ROOT/data/__init__.py" "$PACKAGE_ROOT/data/__init__.py"
cp "$REPOSITORY_ROOT/data/csv_io.py" "$PACKAGE_ROOT/data/csv_io.py"

# The model configuration resolves this approved feature policy relative to the
# extracted package root.
mkdir -p "$PACKAGE_ROOT/artifacts/feature_selection"
cp "$REPOSITORY_ROOT/artifacts/feature_selection/final_feature_recommendations.csv" \
   "$PACKAGE_ROOT/artifacts/feature_selection/final_feature_recommendations.csv"

find "$PACKAGE_ROOT" -type d -name __pycache__ -prune -exec rm -rf {} +

rm -f trainer.tar trainer.tar.gz
tar -C "$BUILD_DIR" -cf trainer.tar package
gzip trainer.tar

ARCHIVE_SHA256=$(shasum -a 256 trainer.tar.gz | awk '{print $1}')
gsutil cp trainer.tar.gz "$TRAINER_PACKAGE_URI"

echo "Trainer archive: $TRAINER_PACKAGE_URI"
echo "Trainer archive SHA-256: $ARCHIVE_SHA256"
