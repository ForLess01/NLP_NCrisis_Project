#!/bin/sh
# Render verified evidence only; no network, tests, server changes or inference.
set -eu
cd "$(dirname "$0")/.."
if [ -n "${NCRISIS_REPORT_PYTHON:-}" ]; then
  exec "$NCRISIS_REPORT_PYTHON" scripts/build-report.py
elif python3 -c 'import reportlab, PIL' >/dev/null 2>&1; then
  exec python3 scripts/build-report.py
else
  bundled="$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python"
  if [ ! -x "$bundled" ]; then
    echo 'ReportLab/Pillow unavailable. Set NCRISIS_REPORT_PYTHON to a compatible interpreter.' >&2
    exit 1
  fi
  exec "$bundled" scripts/build-report.py
fi
