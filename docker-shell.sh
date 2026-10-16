#!/usr/bin/env bash
set -e

# Prevent Git Bash on Windows from converting Linux container paths.
if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" ]]; then
    export MSYS_NO_PATHCONV=1
fi