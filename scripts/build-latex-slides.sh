#!/bin/sh
# Builds the Beamer deck and its speaker-notes companion with pdfLaTeX (latexmk).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT/reports/presentacion"
for doc in presentacion presentacion-notas; do
  latexmk -pdf -outdir=build -interaction=nonstopmode -halt-on-error "$doc.tex" > "build-$doc.log" 2>&1 \
    || { tail -n 40 "build-$doc.log" >&2; exit 1; }
done
cp build/presentacion.pdf "$ROOT/reports/NCrisis-Presentacion.pdf"
cp build/presentacion-notas.pdf "$ROOT/reports/NCrisis-Notas-Orador.pdf"
printf 'Compiled: reports/NCrisis-Presentacion.pdf and reports/NCrisis-Notas-Orador.pdf\n'
