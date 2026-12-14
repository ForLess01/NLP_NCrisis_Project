#!/bin/sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
BUILD=$(mktemp -d "${TMPDIR:-/tmp}/ncrisis-slides.XXXXXX")
cd "$ROOT/reports"
xelatex -no-shell-escape -interaction=nonstopmode -halt-on-error -output-directory="$BUILD" NCrisis-Presentacion.tex > "$BUILD/build.log"
xelatex -no-shell-escape -interaction=nonstopmode -halt-on-error -output-directory="$BUILD" NCrisis-Presentacion.tex >> "$BUILD/build.log"
cp "$BUILD/NCrisis-Presentacion.pdf" "$ROOT/reports/NCrisis-Presentacion.pdf"
printf 'Compiled: reports/NCrisis-Presentacion.pdf\nLogs: %s\n' "$BUILD"
