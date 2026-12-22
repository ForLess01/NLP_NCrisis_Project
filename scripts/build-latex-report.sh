#!/bin/sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
BUILD=$(mktemp -d "${TMPDIR:-/tmp}/ncrisis-latex.XXXXXX")
trap 'rm -rf "$BUILD"' EXIT HUP INT TERM
cd "$ROOT/reports"
if ! command -v xelatex >/dev/null 2>&1; then
  printf 'XeLaTeX and an installed copy of Times New Roman are required.\n' >&2
  exit 1
fi
xelatex -no-shell-escape -interaction=nonstopmode -halt-on-error -output-directory="$BUILD" NCrisis-Final-Report.tex > "$BUILD/build.log"
xelatex -no-shell-escape -interaction=nonstopmode -halt-on-error -output-directory="$BUILD" NCrisis-Final-Report.tex >> "$BUILD/build.log"
xelatex -no-shell-escape -interaction=nonstopmode -halt-on-error -output-directory="$BUILD" NCrisis-Final-Report.tex >> "$BUILD/build.log"
cp "$BUILD/NCrisis-Final-Report.pdf" "$ROOT/reports/NCrisis-Final-Report.pdf"
printf 'Compiled reports/NCrisis-Final-Report.pdf\n'
