# NCrisis real data and usable workspace
Objective: remove every fabricated or demo-prepared path from the running app, add real public emergency sources next to manual input, and make the interface usable for a first-time user.
Branch: `feat/ncrisis-platform`. Delivery: `single-pr` (no PR authorized), work-unit commits. Runner: `uv run pytest -q`; browser: `npx playwright test tests/browser` against a running server.

## Specs
- S1 — "No quiero una demo falsa o hardcodeada... quiero algo que realmente sea funcional completamente y no tenga cosas preparadas o inventadas". The running app must not offer fabricated content: remove the field demo, synthetic demo, `seed` CLI, synthetic default evaluation gold, hardcoded 24-case model comparison and its copy, the static Datasets table, and demo-bound starter questions. Synthetic data may remain only as test fixtures.
- S2 — User answered "ambos" for live public sources plus manual input. Fetch real reports on demand from USGS (earthquakes GeoJSON) and GDACS (global disaster alerts), store them in SQLite with source IDs, source URL, and source-provided time/coordinates marked as source metadata (not NLP extraction). ReliefWeb v2 is supported only with an approved appname configured server-side (assumption: `NCRISIS_RELIEFWEB_APPNAME`); without it the source reports itself unavailable and sends no request. Fixed allowlisted hosts only; bounded size/time; no fabricated fallback on network failure.
- S3 — Manual paste and CSV/JSONL upload stay as the second real input path.
- S4 — "generar una interfaz ademas realmente usable por el usuario". The UI guides a first-time user from empty state to real data (sources or own reports), shows per-source sync results/errors, computes dataset counts from the database, and derives any suggestions from stored data.
- S5 — Assumption: evaluation runs only on gold the user supplies; the UI states that no gold means no score.

## Tasks
- [x] T1 — S2: `sources.py` connectors + `GET /api/sources`, `POST /api/sources/{name}/sync`, tests with mocked transport plus one real USGS/GDACS check. Route: inline (no writer trigger). Commit 7554417; RED (module missing) → GREEN 9+1 tests; real sync USGS 104 / GDACS 100, resync 104 duplicates. Assess: medium, under_budget.
- [x] T2 — S1, S5: remove demo endpoints/CLI/default gold/challenge, keep fixtures in tests, add `/api/datasets` counts. Route: inline. Commit 66403f0; RED 3 new API tests → GREEN; suite 120 passed. Synthetic data moved to tests/fixtures.py, challenge gold to tests/data/.
- [x] T3 — S3, S4: UI sources panel, empty states, data-derived datasets/suggestions, remove demo buttons; update Playwright journeys. Route: delegated writer; trigger: long-session context backstop (parent context large after T1/T2). Commit 24cfed6; writer RED 10/14 fail on old UI → GREEN 14/14; parent seam run 14 passed against final backend; live USGS fetch in Chromium 104 stored.
- [x] T4 — Docs (README, PRODUCT, operations) and closure checks. Route: inline. Commit 2cdd554 (start.sh replaces demo.sh, fresh runtime/workspace.sqlite).
- [x] T5 — S4 (usability defect found in T3 live check): 104 USGS quakes produced 5350 uncertain review pairs. Route: inline. Commit fdc2e08: source-aware rule-out (distinct USGS/GDACS IDs, >300 km, >1 h origin) prefiltered in SQL; decimal-safe sentence split. RED → GREEN; differential on 40 fixture texts identical; live USGS+GDACS → 30 cross-source duplicate pairs.

## Log
- L1 (2026-12-14, user): "No quiero una demo falsa o hardcodeada... quiero algo que realmente sea funcional completamente y no tenga cosas preparadas o inventadas comprendes?  trabajemos en ello en generar una interfaz ademas realmente usable por el usuario..."
- L2 (2026-12-14, user): "creo que ambos estaria bien o tu que dices? para crear un gran proyecto"
- L3: Explorer map: DB starts empty; fabricated content is opt-in via `/api/field-demo`, `/api/demo`, `seed`, default `FIXTURES` gold (circular: spans from the baseline itself), `/api/challenge`, static Datasets view, prompts in `field.js:96-98`.
- L4: Verified live: USGS `summary/4.5_week.geojson` (104 features) and GDACS `geteventlist/SEARCH` (100 features) answer without keys. ReliefWeb requires an approved appname since 2025-11-01 (HTTP 400 missing, 403 unapproved); POST `/v2/reports?appname=`; `body` is Markdown; no coordinates in reports.
- L5: T1/T2 done. UI still calls removed /api/demo, /api/field-demo, /api/challenge until T3. `uv.lock` appeared untracked from `uv run`; not committed (dependency surface, user decision).
- L6: T3–T5 done; suite 125 passed, browser 14 passed. Branch assess vs 383d0fc: high (shell_process from start.sh), 1379 lines, review_due. START returned consent envelope, lineage review-b5b948f31f598f2a; awaiting user consent. Open: reports/ LaTeX report and slides still describe the old demo; .env.example and uv.lock untracked; ReliefWeb needs user-requested appname.
