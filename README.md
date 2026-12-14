# NCrisis 2.0 · Emergency intelligence

A local-first emergency-report NLP application. Import sources, extract bilingual evidence, compare candidate incidents, preserve conflicting claims, review decisions, and export the evidence ledger. A deterministic baseline works without models or API keys.

## Run the EV4 demo

From the repository root, run `sh scripts/demo.sh` and open [the assistant](http://127.0.0.1:8076/#assistant). The demo uses a separate persistent database (`runtime/ncrisis-ev4.sqlite`), offline inference and no provider keys. Stop with Ctrl+C.

On a new machine, install the optional dependencies and download the pinned weights **once** before launching:

```sh
uv sync --extra neural
.venv/bin/python scripts/prepare-models.py --with-generator
```

1. Choose **Overview → Load field demo**. The eight bilingual examples, including dates and city-center coordinates, are synthetic. Repeating the action does not add duplicates.
2. Ask **¿Qué pasó en Puno?** and **¿Qué necesitan?**. Open both citations. The reports mention 120 and 135 families; neither a sum nor a confirmed count is justified.
3. In **Assistant → Settings**, enable **Draft answer with Qwen** and ask **¿Qué sucedió en Quito?**. Compare the Spanish translation to the original English sentence. Try **¿Qué se reportó en París?** to demonstrate missing evidence.
4. Open **Evaluation → Compare models**. This compares the lexicon against a hybrid of MiniLM, hand-written context exclusions and semantic prototypes on the same 24 synthetic cases. This is a development diagnostic, not an independent test set or a measure of chatbot accuracy.

For a separate real-event example, import `data/usgs-sample.jsonl` as generic JSONL and analyze pending reports. These are English/Spanish adaptations of three [USGS event records](https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/significant_month.geojson), not verbatim articles. Each record retains the original title, event ID and permalink in metadata. The offline map uses [Natural Earth](https://www.naturalearthdata.com/) public-domain 1:110m country boundaries.

### What the assistant does

- Searches up to 500 recent active, analyzed mentions and returns up to six distinct, cited sentences. Rejected mentions are excluded on each request. The browser keeps 30 turns in memory and sends only previous citation IDs for follow-ups. Reload to clear history.
- The semantic engine uses [multilingual MiniLM](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2) with cosine similarity and explicit filters. The separate keyword mode works without model files. Only new or pending documents can be analyzed; use a new source version to replace a completed analysis.
- The factual summary comes from extracted fields. Optional [Qwen2.5 0.5B Instruct](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct) drafts from the top retrieved excerpt, translating when languages differ. Checks for event names, places and numbers cannot verify every statement. Inspect the original quote. Similarity is not confidence. Different counts for the same event type, place, day and unit suppress the draft.
- The map shows up to 250 recent geotagged documents, including pending ones. It does not guess missing coordinates. Counts refer to separate source versions.

Run the comparison without the browser:

```sh
PYTHONPATH=src .venv/bin/python -m ncrisis evaluate --provider baseline --gold data/evaluation/pe-es-challenge-v1.json
PYTHONPATH=src .venv/bin/python -m ncrisis evaluate --provider minilm --gold data/evaluation/pe-es-challenge-v1.json
```

## Baseline-only workspace

```sh
uv sync
uv run python -m ncrisis serve --port 8000
# Open http://127.0.0.1:8000
```

The service binds **127.0.0.1 only**. Defaults write SQLite to `runtime/ncrisis.sqlite`. The initial workspace is empty; **Load synthetic demo** is an explicit optional action. No external dataset or inference request runs at startup.

```sh
uv run python -m ncrisis seed           # explicit synthetic demo + baseline analysis
uv run python -m ncrisis evaluate      # fixed synthetic diagnostic JSON
uv run pytest -q
uv run python -m compileall -q src
node --check src/ncrisis/static/app.js
```

If a resolver cannot access PyPI, `uv sync` fails; this is not a successful installation. The implementation can also run using an existing Python environment with FastAPI, Pydantic 2, Uvicorn and pytest: `PYTHONPATH=src python3 -m ncrisis serve`. HTTP transport uses the standard library; tests distinguish real HTTP integration from injected provider fixtures.

## Workflow

1. **Ingest** a report, CSV, or JSONL. Generic files require `text`; HumSet files require `excerpt` and a stable `entry_id`. UTF-8/BOM supported, maximum 32 MiB / 100,000 records / 30,000 characters per text. Imports reject atomically on invalid records or source-version conflicts.
2. **Analyze pending reports**, selecting an available provider. See actual success/partial/failure counters in Overview.
3. Inspect Documents and Incidents. Each sentence mention and claim retains source offsets. Multiple event types in one sentence are marked ambiguous.
4. **Human review** compares two observations: same incident, separate incidents, or reject the left mention. A rationale and optimistic version are mandatory.
5. Export JSON, or run an evaluation against fixed synthetic data / independently annotated gold.

### Generic source schema

```csv
source_namespace,source_id,version,text,language,event_time,published_at
agency,report-1,1,Flood in Lima damaged 12 homes.,en,2024-02-01,2024-02-02
```

Optional fields: `country`, `lat`, `lon`, JSONL `metadata`. Dates must be ISO format. Coordinates must be numeric and provided together. If generic `source_id` is absent, the text hash is used within its namespace; independent publishers should supply distinct namespaces. An existing namespace/ID/version cannot change: increment `version`.

## Providers

| Provider | Behavior | Requirement |
|---|---|---|
| Baseline | English/Spanish event lexicon + literal evidence spans | None |
| Hybrid MiniLM | Bilingual context rules + lexical and semantic event candidates | `neural` extra and local MiniLM weights |
| Ollama | Disabled by user; historical adapter retained | No health/inference/warm-up requests while disabled |
| TypeSafe Jev | SystemOne numeric `noul` classification, direct or Vercel-compatible route | Matching route-specific server key; explicit inference job |

```sh
export NCRISIS_OLLAMA_ENABLED=false
export NCRISIS_JEV_URL=https://ai-gateway.vercel.sh/typesafe/v1/systemone
export NCRISIS_JEV_MODEL=typesafe-ai/jev
# AI_GATEWAY_API_KEY is supplied securely server-side, never pasted into commands/code.
```

Jev `noul` answers are numeric probabilities, not booleans. The application accepts probabilities ≥0.9, rejects ≤0.1, and **abstains on the whole document** between those thresholds. Abstention creates an explicit `provider_uncertain` trace, no mentions, and a failed/retryable document—not a false-negative classification. Source evidence displays accepted/rejected/uncertain candidate probabilities and thresholds. Server settings `NCRISIS_JEV_ACCEPT_THRESHOLD` / `NCRISIS_JEV_REJECT_THRESHOLD` must satisfy `0 ≤ reject < 0.5 < accept ≤ 1`. These are conservative application policy, not validated calibration.

Ollama is disabled by default and by the current user configuration: neither health, analysis nor evaluation may contact it. Preserved Ollama traces are historical records. Jev health reports only public route/model and matching-key presence, never a paid query. **No fallback** silently substitutes baseline for a failed provider. Jev is a fixed-candidate classifier and cannot recover events absent from the lexicon. Live provider results and scientific accuracy require separate verification.

### Exact Jev routes and credentials

| Exact allowed endpoint | Default model | Only accepted credential |
|---|---|---|
| `https://api.typesafe.ai/v1/systemone` (code default) | `jev-latest` | `TYPESAFE_API_KEY` |
| `https://ai-gateway.vercel.sh/typesafe/v1/systemone` | `typesafe-ai/jev` | `AI_GATEWAY_API_KEY` |

There is no alternate-key fallback. Userinfo, query/fragment, ports, trailing slashes/dots, host variants and redirects are rejected; browser input cannot change routes. The compatibility contract preserves numeric Noul and snake-case token usage. See [Vercel's official TypeSafe API guide](https://vercel.com/docs/ai-gateway/sdks-and-apis/typesafe).

Successful HTTP classification responses retain only validated probabilities, safe token counts and a finite numeric cost when supplied in the response; cost units are not inferred and absent cost is not fabricated as zero. `provider_uncertain` means HTTP succeeded but the document policy abstained, not that the provider HTTP request failed. No automatic retries or alternative providers can silently incur extra calls. Key configuration alone does not verify account balance, credits, expiration or live access.

## Browser verification

The browser journeys use **Node Playwright**, not the Python Playwright package. Use an existing compatible runner/browser cache when available. If absent, install pinned disposable test tooling explicitly:

```sh
npm install --prefix /tmp/ncrisis-browser-tools playwright@1.62.1
node /tmp/ncrisis-browser-tools/node_modules/playwright/cli.js install chromium
# Terminal 1 (disposable DB; browser journeys mutate data)
uv run python -m ncrisis serve --port 8000 --db /tmp/ncrisis-browser.sqlite
# Terminal 2
NODE_PATH=/tmp/ncrisis-browser-tools/node_modules NCRISIS_TEST_URL=http://127.0.0.1:8000 \
  node /tmp/ncrisis-browser-tools/node_modules/playwright/cli.js test tests/browser/workbench.spec.cjs --workers=1
```

Tests cover real import/analysis/review/export, literal hostile HTML, invalid JSONL, navigation, widths 375/768/1280, and a labeled intercepted pagination-metadata UI regression. The latter checks UI logic; real HTTP tests separately prove the pagination endpoint. Browser and model checks are not implied by unit tests.

## Source checks and language policy

`sh scripts/check-source.sh` performs check-only Python compilation, JavaScript syntax and Git whitespace checks. There is no source-mutating normalizer configured; run these checks before candidate freeze.

The baseline explicitly supports declared `en` / `es` (including regional variants). Other declared languages produce `unsupported_language`, retained trace evidence and an `unsupported` retryable source—not a successful zero-event relevance classification. For `unknown`, the English/Spanish lexicon runs without automatic language detection. Zero lexical candidates do **not** prove the document irrelevant or identify its language. Inspect source language before scientific evaluation. Uploaded gold may declare `language`; unsupported baseline gold fails explicitly.

## Trust and limitations

This is a **single-user local workbench, not a production multi-user service**. Trusted Host, same-origin + per-process token mutation protection, fixed provider destinations, literal DOM rendering, bounded input/output and CSP reduce browser attack surfaces. Local users/processes can access the ledger. Do not expose it to LAN/public interfaces or import sensitive data without authorization.

No corpus-wide metrics or million-row integration are claimed. Synthetic fixtures are explicitly labeled and lexicon-aligned. Similarity is not causal proof; unknown event time/location stays unknown. Candidate comparison is capped at 100 recent same-type mentions, so older matches may be missed. Different damage counts remain observations/conflicts, never a summed total.

See [architecture](docs/architecture.md), [operations](docs/operations.md), and [dataset audit](docs/datasets.md).

## Prior verified candidate report

The existing report describes the earlier verified candidate, including historical Ollama checks and Jev-unconfigured state. Vercel integration proof and a refreshed report are pending; do not treat those earlier provider states as current.

- [Spanish prior-candidate report (PDF)](reports/NCrisis-Final-Report.pdf)
- [Matching Markdown report](reports/NCrisis-Final-Report.md)
- [Verification ledger and screenshot provenance](reports/evidence/verification.json)

Rebuild without network requests, tests or model inference:

```sh
sh scripts/build-report.sh
python3 -m py_compile scripts/build-report.py
pdfinfo reports/NCrisis-Final-Report.pdf
pdftoppm -png reports/NCrisis-Final-Report.pdf /tmp/ncrisis-report-page
```

The renderer uses ReportLab/Pillow from `NCRISIS_REPORT_PYTHON`, a compatible system Python, or the existing Codex bundled Python. It verifies the eleven original screenshot hashes before rendering; Markdown/PDF share one content definition. Fonts default to macOS Arial TTF; other hosts can set `NCRISIS_REPORT_FONT_REGULAR` and `NCRISIS_REPORT_FONT_BOLD` to compatible TTF files. PDF metadata and narrative dates are pinned to the evidence cutoff for reproducibility. This is a rendering workflow, not a fresh experiment or a claim that a clean installation was proved.

The session preview was verified at `http://127.0.0.1:8076`; its process lifetime is session-scoped. Use the normal serve command to start your own local workspace later.
