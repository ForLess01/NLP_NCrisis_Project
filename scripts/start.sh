#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
if [ ! -x .venv/bin/python ]; then
    echo "Prepare the local environment first: uv sync --extra neural" >&2
    exit 1
fi
export PYTHONPATH=src HF_HUB_OFFLINE=1 NCRISIS_OLLAMA_ENABLED=false
unset AI_GATEWAY_API_KEY TYPESAFE_API_KEY
exec .venv/bin/python -m ncrisis serve --db runtime/ncrisis-ev4.sqlite --port 8076
