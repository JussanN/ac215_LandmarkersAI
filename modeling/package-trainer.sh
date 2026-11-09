#!/bin/sh
# Build the packaged Vertex trainer archive.
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$SCRIPT_DIR"

rm -f trainer.tar trainer.tar.gz
tar cvf trainer.tar package
gzip trainer.tar
: "${GCS_BUCKET_URI:?Set GCS_BUCKET_URI to the trainer package bucket URI}"
gsutil cp trainer.tar.gz "$GCS_BUCKET_URI/trainer.tar.gz"
