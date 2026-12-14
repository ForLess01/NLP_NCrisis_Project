#!/bin/sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
BUILD=$(mktemp -d "${TMPDIR:-/tmp}/ncrisis-slides.XXXXXX")
trap 'rm -rf "$BUILD"' EXIT HUP INT TERM
cd "$ROOT/reports"
for pass in 1 2; do
  xelatex -no-shell-escape -interaction=nonstopmode -halt-on-error -output-directory="$BUILD" NCrisis-Presentacion.tex >> "$BUILD/build.log" \
    || { tail -n 40 "$BUILD/build.log" >&2; exit 1; }
done
cp "$BUILD/NCrisis-Presentacion.pdf" "$ROOT/reports/NCrisis-Presentacion.pdf"
printf 'Compiled: reports/NCrisis-Presentacion.pdf\n'
