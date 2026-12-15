# Run, inspect, recover

Use one local NCrisis process per database. Keep sensitive ledger files private. Provider configuration is server-side environment, not browser storage.

## Normal operation

| Action | Command / behavior |
|---|---|
| Serve | `uv run python -m ncrisis serve --port 8000 --db runtime/ncrisis.sqlite` |
| Start workspace | `sh scripts/start.sh` (DB `runtime/workspace.sqlite`, port 8076) |
| ReliefWeb source | set `NCRISIS_RELIEFWEB_APPNAME` to an approved appname before starting |
| COEN-INDECI source | Sync the latest 30 Spanish-language PDFs from Sources (network required, no key). This does not populate the evaluation cache. |
| Inspect Peru results offline | Read [the saved evaluation](../reports/evidence/indeci-evaluation.json) and [label definitions](datasets.md#coen-indeci-evaluation). |
| Repeat the Peru experiment | Follow the [evaluation commands](../README.md#peru-can-ncrisis-find-an-earlier-report-on-the-same-emergency). Only `fetch` needs the network. `evaluate` and `link` use `runtime/datasets/indeci/reports.jsonl` and overwrite parts of the saved evaluation. |
| Diagnostic | `uv run python -m ncrisis evaluate --provider baseline` |
| Linking check (source-metadata labels) | `uv run python -m ncrisis evaluate-linking --db runtime/workspace.sqlite` |
| Linking threshold calibration | `uv run python scripts/link-calibration.py` (public USGS/GDACS history, no key) |
| Jev threshold calibration | `uv run python scripts/relevance-calibration.py fetch\|collect\|calibrate --dataset dsm` (collect makes paid Jev calls) |
| Export | UI **Export evidence** or `GET /api/export` |
| Provider inventory | Providers view; Disabled Ollama: no request. Jev: public route/model and matching-key presence only |
| Retry failures | Ingest → Analyze pending reports includes pending, failed and unsupported documents |

`sh scripts/start.sh` reads `.env` and `.env.local` through `uv` if present. Exported variables take precedence. The launcher keeps local weights offline and Ollama disabled. Direct `python -m ncrisis serve` uses only the process environment. Restart after changing settings. Keys must never enter Git, screenshots, source uploads, or browser local storage.

## Restart and backups

Graceful shutdown waits for queued local workers. A crash leaves pending/running jobs in SQLite; next startup marks them `interrupted` with an explicit recovery message. Re-submit a job; the system is not a durable distributed queue. Completed source analysis is idempotent and preserves reviewed history. To compare providers, run each against the same user-supplied gold rather than relabeling already analyzed documents. A failed source fetch is recorded in `source_syncs` and imports nothing; fetch again deliberately.

For a consistent backup use SQLite's backup API, or stop the server before copying database files. Do not copy only the main database while active WAL writes are occurring. JSON export is an evidence interchange format, not a backup restore command.

## Failure semantics

- **Invalid import:** entire upload rejected before ledger changes. Changed content for an existing source/version also rolls back the upload; supply a new version.
- **Worker queue full:** 422; wait and submit again. Two foreground process workers and four active/queued slots bound provider work.
- **Unsupported baseline language:** a declared language outside English/Spanish creates `unsupported_language` trace evidence and an `unsupported` retryable source, without producing negative relevance. Unknown language is not detected automatically; the restricted lexicon may run but zero candidates do not establish irrelevance.
- **Provider offline/timeout/malformed:** affected documents and traces fail explicitly; mixed jobs are `partial`. No invisible fallback and no unbounded retry loop.
- **Jev uncertainty:** a successful provider HTTP response with numeric `noul` probabilities between configured reject/accept thresholds abstains atomically on the whole document. No events are silently accepted or dropped. The job fails (or is partial across documents), the source is retryable, and its evidence panel/export retains per-candidate probabilities, thresholds, resolved model and `provider_uncertain`. Inspect original evidence before explicitly selecting another provider.
- **Jev unconfigured:** request rejected before network inference. Gateway uses AI_GATEWAY_API_KEY exclusively; direct TypeSafe uses TYPESAFE_API_KEY exclusively. Credentials never fall back across routes. Live inference requires explicit authorization.
- **Stale review:** 409; reload and inspect updated evidence. Resolved reviews are immutable; a later relation cannot silently overwrite earlier consolidation.
- **Lost connection:** UI retains a visible error and retry action. Jobs remain inspectable after reconnect/restart.

## Verification without network

If `uv sync` cannot reach PyPI, it fails explicitly. Existing compatible Python with FastAPI/Pydantic 2/Uvicorn/pytest can run `PYTHONPATH=src python3 -m pytest -q`; real HTTP tests launch owned disposable loopback processes and require socket permission. Provider unit tests use labeled injected transport and never prove a live model/API success. Browser tests mutate a disposable database only.

## Source normalization

No source-mutating normalizer is configured. `sh scripts/check-source.sh` is deterministic check-only compilation, JavaScript syntax and Git whitespace verification; execute it before freezing a candidate.

## Build the report and slides

`sh scripts/build-latex-report.sh` and `sh scripts/build-latex-slides.sh` compile `reports/*.tex` twice with XeLaTeX and the bundled fonts. Neither script imports data, runs tests or calls providers. Render the pages and inspect them after any change.

## Current provider routing policy

Set `NCRISIS_OLLAMA_ENABLED=false`: health, analysis and evaluation reject/no-op before any Ollama network access. Do not query or stop an unowned Ollama service; existing traces are historical evidence only. The flag defaults to false.

Current authorized Jev route: `NCRISIS_JEV_URL=https://ai-gateway.vercel.sh/typesafe/v1/systemone`, `NCRISIS_JEV_MODEL=typesafe-ai/jev-1.14.0` (the default on this route), with a securely supplied server-side `AI_GATEWAY_API_KEY`. Direct TypeSafe remains a separate exact allowlisted endpoint using only `TYPESAFE_API_KEY`. Do not print environment files, keys, headers or raw provider response bodies. The app does not auto-load `.env`; a trusted launcher must inject configuration.

Jev traces distinguish successful HTTP transport from accepted/rejected/uncertain domain policy. Safe snake-case input/output token counts and finite nonnegative response cost are retained when provided; absent cost stays unknown and currency is not inferred. No credits, expiry, budgets or account access are asserted from key presence. Existing PDF/Markdown reports remain the prior verified candidate until independent Gateway proof and report refresh.
