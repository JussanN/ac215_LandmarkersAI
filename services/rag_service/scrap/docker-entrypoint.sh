#!/bin/bash
set -e

echo "=========================================="
echo "LandmarkersAI RAG Service Container Ready"
echo "=========================================="
echo "Architecture: $(uname -m)"

# Activate virtual environment
echo "Activating virtual environment..."
source /home/app/.venv/bin/activate

echo "Environment ready!"
echo "Python version: $(python --version)"
echo "UV version: $(uv --version)"

# If no arguments passed to container, open bash shell; otherwise, run passed command
if [ $# -eq 0 ]; then
    exec /bin/bash
else
    exec "$@"
fi