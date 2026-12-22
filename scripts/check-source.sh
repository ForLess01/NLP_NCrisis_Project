#!/bin/sh
# Check-only source verification; this command does not normalize or mutate source.
set -eu
python3 -m compileall -q src
node --check src/ncrisis/static/i18n.js
node --check src/ncrisis/static/field.js
node --check src/ncrisis/static/app.js
node --check tests/browser/workbench.spec.cjs
git diff --check
