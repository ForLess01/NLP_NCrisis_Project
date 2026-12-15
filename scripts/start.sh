#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
if [ ! -x .venv/bin/python ]; then
    echo "Prepare the local environment first: uv sync --extra neural" >&2
    exit 1
fi
# Parse optional settings as data. Exported credentials take precedence.
set --
for file in .env .env.local; do
    if [ -f "$file" ]; then
        set -- "$@" --env-file "$file"
    fi
done
if [ "$#" -gt 0 ]; then
    set -- uv run --offline --no-project "$@" --
fi

# Resolve the database and port after loading settings; keep local models offline.
exec "$@" sh -c '
    export PYTHONPATH=src HF_HUB_OFFLINE=1 NCRISIS_OLLAMA_ENABLED=false
    exec .venv/bin/python -m ncrisis serve --db "${NCRISIS_DB:-runtime/workspace.sqlite}" --port "${NCRISIS_PORT:-8076}"
'
