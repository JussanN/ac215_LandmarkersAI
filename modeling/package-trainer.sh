#!/bin/sh
# Build the packaged Vertex trainer archive.
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$SCRIPT_DIR"

rm -f trainer.tar trainer.tar.gz
tar cvf trainer.tar package
gzip trainer.tar
printf '%s\n' "$SCRIPT_DIR/trainer.tar.gz"
