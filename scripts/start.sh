#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
if [ ! -x .venv/bin/python ]; then
    echo "Prepare the local environment first: uv sync --extra neural" >&2
    exit 1
fi
# Model weights load offline; public sources (USGS, GDACS, ReliefWeb) are fetched only when you click Fetch latest.
export PYTHONPATH=src HF_HUB_OFFLINE=1 NCRISIS_OLLAMA_ENABLED=false
unset AI_GATEWAY_API_KEY TYPESAFE_API_KEY
exec .venv/bin/python -m ncrisis serve --db "${NCRISIS_DB:-runtime/workspace.sqlite}" --port "${NCRISIS_PORT:-8076}"
