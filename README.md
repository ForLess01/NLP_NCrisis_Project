# NCrisis 2.0 · Emergency intelligence

A local-first emergency-report NLP application. Import sources, extract bilingual evidence, compare candidate incidents, preserve conflicting claims, review decisions, and export the evidence ledger. A deterministic baseline works without models or API keys.

## Start

From the repository root, run `sh scripts/start.sh` and open <http://127.0.0.1:8076>. It uses `runtime/workspace.sqlite` (override with `NCRISIS_DB`) and starts empty: the app ships no demo or sample records. Stop with Ctrl+C.

The launcher reads `.env` and `.env.local` with `uv` when present. Shell exports take precedence. Restart after changing settings. In **Providers**, `configured_unverified` means the matching Jev key is present; no inference request was made. Baseline remains the default for analysis.

On a new machine, install the optional dependencies and download the pinned weights **once**:

```sh
uv sync --extra neural
.venv/bin/python scripts/prepare-models.py --with-generator
```

## Getting data in

There are two real paths, and both end in the same SQLite ledger:

1. **Live public sources.** In **Sources**, choose **Fetch latest**. Nothing is fetched at startup or in the background.
   - [USGS earthquakes](https://earthquake.usgs.gov/earthquakes/feed/): magnitude 4.5+ worldwide, past 7 days. No key.
   - [GDACS](https://www.gdacs.org/): current earthquake, cyclone, flood, volcano, drought and wildfire alerts. No key.
   - [ReliefWeb](https://reliefweb.int/): latest 25 humanitarian reports in full text. Since 1 November 2025 the API only answers requests carrying an **approved** appname ([API docs](https://apidoc.reliefweb.int/)). Request one, then start the server with `NCRISIS_RELIEFWEB_APPNAME=<your-approved-appname>`. Without it, ReliefWeb is shown as unconfigured and no request is sent.
   - [COEN-INDECI](https://portal.indeci.gob.pe/) (Peru): latest 30 complementary emergency reports, in Spanish. No key. The list comes from the portal's public WordPress media API and each report is read from its PDF.
2. **Your own reports.** Paste a report, or upload CSV/JSONL (see the schema below).

How source records are stored:

- Text is taken verbatim from source fields: the USGS title plus its event type, the GDACS alert description without HTML, the ReliefWeb title plus body, and for COEN-INDECI the report title, the description of the facts and the contextual information. COEN-INDECI tables, staff names and page furniture are left out.
- COEN-INDECI department, province and district come from the report title and its own tables, never from the narrative; the province stays empty when the PDF glues the table cells and the damage table does not name it. Each report keeps its number, its sequence ("Reporte N.º k") and the earlier reports it cites.
- Coordinates, event time, country and administrative location reported by the source are stored as source metadata (`metadata.source_fields`), not as NLP extraction. Each record keeps its original URL.
- Every fetch is bounded to fixed HTTPS hosts, 8 MiB and 20 seconds, with no proxy or redirects. A failed fetch imports nothing and records the error. There is no fallback data.
- Re-fetching is idempotent. An updated source event becomes a new version, and the map shows the latest version only.
- Linking uses source metadata only to rule pairs **out**, never to merge them. Two USGS (or two GDACS) records with different IDs are distinct events. Records whose source coordinates are more than 300 km apart are distinct. For USGS/GDACS pairs, origin times more than 1 hour apart are distinct. What remains, typically the same earthquake reported by both USGS and GDACS, goes to human review.
- Text extraction reads places after *in/near/en/cerca de*, after Spanish administrative nouns (`distrito de Totos`, `distrito y provincia de Piura`, `los sectores de Coapata y Barrerías`, `distrito Lurigancho Chosica`), and in distance-direction phrases such as `36 km WNW of Ollagüe, Chile`, where the place and each comma-separated region are separate evidence. Places compare without case or accents. Different places do not discard a pair: sources name one area at different granularity (`Alaska` and `United States`), so the pair goes to review without the place bonus. Only different event types discard a pair. Event times compare as instants and match within 60 seconds, so `…00:32:25.551+00:00` and `…00:32:25` are the same time.

### What the assistant does

- Searches up to 500 recent active, analyzed mentions and returns up to six distinct, cited sentences. Rejected mentions are excluded on each request. The browser keeps 30 turns in memory and sends only previous citation IDs for follow-ups. Reload to clear history.
- The semantic engine uses [multilingual MiniLM](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2) with cosine similarity and explicit filters. The separate keyword mode works without model files.
- The factual summary comes from extracted fields. Optional [Qwen2.5 0.5B Instruct](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct) drafts from the top retrieved excerpt, translating when languages differ. Checks on event names, places and numbers cannot verify every statement, so inspect the original quote. Similarity is not confidence. Different counts for the same event type, place, day and unit suppress the draft.
- The map shows up to 250 recent geotagged records. It does not guess missing coordinates. The base map uses [Natural Earth](https://www.naturalearthdata.com/) public-domain 1:110m boundaries.

### Evaluation

There is no built-in gold. An evaluation needs annotated JSON that you supply (`name`, `records[]` with `id`, `text`, `relevant`, `spans[]`, `event_types[]`, optional `incident`, and `synthetic: true` when invented). Results apply only to that gold.

```sh
uv run python -m ncrisis evaluate --provider baseline --gold path/to/gold.json
```

A provider may abstain (`provider_uncertain`) or fail on a record. The record is then counted under `outcomes` and left out of the metrics, which cover the decided records only; `coverage` is the decided share. Missing or rejected credentials (HTTP 401/403), a disabled or unknown provider stop the run instead. A gold with `spans_annotated: false` reports relevance only and no span metric.

#### CrisisLexT26 (real, human-labeled)

[CrisisLexT26](https://github.com/sajao/CrisisLex) (Olteanu, Vieweg and Castillo, CSCW 2015; MIT-licensed repository) holds about 1,000 tweets from each of 26 crises of 2012–2013, labeled by crowd workers. A download script verifies its SHA-256 and writes two gold files, split by crisis so that no crisis appears in both: calibration (Guatemala and Bohol earthquakes, Colorado wildfires, Philippines floods, Alberta floods, Typhoon Pablo; 200 tweets each) and test (Costa Rica earthquake, Australia bushfire, Colorado floods, Queensland floods, Typhoon Yolanda; 240 each), sampled at each crisis's own prevalence with a fixed seed. The data stays under `runtime/datasets/` and is not committed.

```sh
uv run python scripts/relevance-calibration.py fetch --dataset crisislex
uv run python -m ncrisis evaluate --provider baseline --gold runtime/datasets/crisislex/test.json --max-records 1200
```

"Related and informative" and "Related - but not informative" count as relevant, "Not related" as not relevant; "Not applicable" is dropped. The label means *related to that crisis*: a tweet about a different real earthquake is labeled "Not related", while NCrisis counts it as relevant. Spans are not annotated. On the test crises the lexicon baseline reaches precision 0.884, recall 0.467, F1 0.612 (1,200 tweets).

#### Disasters on Social Media (real, human-labeled)

About 10,000 English tweets labeled by crowd workers as related or not related to disasters (CrowdFlower / Figure Eight), as redistributed by [CrisisBench](https://huggingface.co/datasets/QCRI/CrisisBench-all-lang) (Alam et al., ICWSM 2021; CC BY-NC-SA 4.0) with exact and near duplicates removed. CrisisBench calls the label informative / not informative. Its dev split (935 tweets, 371 relevant) calibrates and its test split (1,710, 662 relevant) verifies. The label counts historical disasters as related. The lexicon baseline reaches precision 0.763, recall 0.195, F1 0.311 on the test split.

```sh
uv run python scripts/relevance-calibration.py fetch --dataset dsm
uv run python scripts/relevance-calibration.py collect --dataset dsm --split calibration   # paid Jev calls
uv run python scripts/relevance-calibration.py calibrate --dataset dsm
```

Linking also has a check that needs no annotation: in a workspace with fetched USGS and GDACS records, source coordinates and origin times label which USGS/GDACS earthquake pairs are the same event (within 50 km and 120 s), and the text pipeline is scored against those labels. It reports the gold margin, extraction coverage, precision/recall/F1 at the threshold production applies (0.86 without times, 0.46 with source times), a threshold sweep, Hits@1/MRR ranking, and how many pairs the metadata rules keep, for text only and for text plus source event time. The database is opened read-only.

```sh
uv run python -m ncrisis evaluate-linking --db runtime/workspace.sqlite
```

These are silver labels from source metadata, not human annotation, and the sweep is in-sample.

The strong-recommendation threshold for USGS/GDACS earthquake pairs that both carry a source origin time is calibrated on such labels over a longer history: chosen on July–September 2026 (3,818 records, 2,731 pairs after the metadata rules) and verified on October–November 2026 (2,587 records, 2,461 pairs). At 0.46, 7 of 878 test recommendations were wrong (upper bound 1.5%) with recall 0.80; at the former 0.86 no pair was recommended. Every pair still goes to human review and nothing merges automatically. User reports and pairs without source times keep 0.86, which is application policy and was not calibrated. Records are cached under `runtime/datasets/history/`.

```sh
uv run python scripts/link-calibration.py
```

### Peru: can NCrisis find an earlier report on the same emergency?

**In 22 of 23 test queries, the first result belonged to the same COEN-INDECI citation chain.** That measures ranking, not the reliability of every suggested link. The [saved evaluation](reports/evidence/indeci-evaluation.json) uses 120 newer reports for development and 120 older reports for testing.

**Extraction.** The report title supplies the hazard label (`INDECI_HAZARDS`), district and department. The location or damage table supplies the province. Predictions use only the description and context. The Spanish rules found the expected type in 116/116 in-scope reports (47 before), including 23 with additional types. Recall was 91.6% for districts, 93.8% for provinces and 23.5% for departments. These [indirect labels](docs/datasets.md#coen-indeci-evaluation) cannot establish precision.

**Department audit.** A [whole-name check](reports/evidence/indeci-departments.json) on description and context found 103 of 119 department names without reading the title: 28 extracted, 75 present but not extracted, 16 without a literal match. A name may identify the reporting institution rather than the incident location.

**Linking.** Among 7,140 test pairs, 42 were connected by citations. At 0.86, text alone produced no strong recommendations. Adding the reported occurrence time yielded 31: 26 agreed with the citations and 5 disagreed. Four discrepancies involved a suspected miscitation between Sapillica and Chongoyape; the fifth linked different districts in Pasco that shared a province and an occurrence time. The 18 positive development pairs did not support a certified threshold. The 0.86 cutoff remains a review policy, not permission to merge.

To collect a **new** sample and evaluate it, use a separate checkout: `fetch` replaces the local cache and the next two commands update the evidence file. The live listing changes over time; do not compare a new run with a historical baseline from a different sample.

```sh
uv run python scripts/indeci-evaluation.py fetch --count 240
uv run python scripts/indeci-evaluation.py evaluate --label after
uv run python scripts/indeci-evaluation.py link
```

## Baseline-only workspace

```sh
uv sync
uv run python -m ncrisis serve --port 8000
# Open http://127.0.0.1:8000
```

The service binds **127.0.0.1 only**. It writes SQLite to `runtime/ncrisis.sqlite` by default and starts empty. No external dataset or inference request runs at startup.

```sh
uv run pytest -q
uv run python -m compileall -q src
node --check src/ncrisis/static/app.js
```

Synthetic records exist only as test fixtures (`tests/fixtures.py`, `tests/data/`).

If a resolver cannot access PyPI, `uv sync` fails; this is not a successful installation. The implementation can also run using an existing Python environment with FastAPI, Pydantic 2, Uvicorn and pytest: `PYTHONPATH=src python3 -m ncrisis serve`. HTTP transport uses the standard library; tests distinguish real HTTP integration from injected provider fixtures.

## Workflow

1. **Ingest** a report, CSV, or JSONL. Generic files require `text`; HumSet files require `excerpt` and a stable `entry_id`. UTF-8/BOM supported, maximum 32 MiB / 100,000 records / 30,000 characters per text. Imports reject atomically on invalid records or source-version conflicts.
2. **Analyze pending reports**, selecting an available provider. See actual success/partial/failure counters in Overview.
3. Inspect Documents and Incidents. Each sentence mention and claim retains source offsets. Multiple event types in one sentence are marked ambiguous.
4. **Human review** compares two observations: same incident, separate incidents, or reject the left mention. A rationale and optimistic version are mandatory.
5. Export JSON, or evaluate against annotated gold you supply.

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
export NCRISIS_JEV_MODEL=typesafe-ai/jev-1.14.0   # the default on this route; thresholds were measured on it
# AI_GATEWAY_API_KEY is supplied securely server-side, never pasted into commands/code.
```

Jev `noul` answers are numeric probabilities, not booleans. The application accepts probabilities ≥0.61, rejects only at exactly 0, and **abstains on the whole document** in between. Abstention creates an explicit `provider_uncertain` trace, no mentions, and a failed/retryable document—not a false-negative classification. Source evidence displays accepted/rejected/uncertain candidate probabilities and thresholds. Server settings `NCRISIS_JEV_ACCEPT_THRESHOLD` / `NCRISIS_JEV_REJECT_THRESHOLD` must satisfy `0 ≤ reject < 0.5 < accept ≤ 1`.

The defaults come from human-labeled tweets, chosen on one split and checked on another with `jev-1.14.0` (`reports/evidence/jev-calibration-dsm.json`). The target was at most 5% wrong decisions at the one-sided 95% upper bound. On Disasters on Social Media, accepting at 0.61 was right 59 of 59 times on the calibration split and 78 of 79 on the test split; that test bound is 5.9%, so the target is **not certified**. Rejecting is unsafe: with the former 0.1, 114 of 646 rejected test tweets were relevant (17.6%), and no rejection threshold met the target on either dataset, so Jev does not reject. The price is coverage: Jev decides about 5% of those tweets and abstains on the rest. On CrisisLexT26, thresholds chosen on calibration crises did not hold on test crises, because its "Not related" label counts other real disasters as unrelated (`reports/evidence/jev-calibration-crisislex.json`).

Ollama is disabled by default and by the current user configuration: neither health, analysis nor evaluation may contact it. Preserved Ollama traces are historical records. Jev health reports only public route/model and matching-key presence, never a paid query. **No fallback** silently substitutes baseline for a failed provider. Jev is a fixed-candidate classifier and cannot recover events absent from the lexicon. Live provider results and scientific accuracy require separate verification.

### Exact Jev routes and credentials

| Exact allowed endpoint | Default model | Only accepted credential |
|---|---|---|
| `https://api.typesafe.ai/v1/systemone` (code default) | `jev-latest` | `TYPESAFE_API_KEY` |
| `https://ai-gateway.vercel.sh/typesafe/v1/systemone` | `typesafe-ai/jev-1.14.0` | `AI_GATEWAY_API_KEY` |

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

No corpus-wide metrics or million-row integration are claimed. Synthetic test fixtures are explicitly labeled and lexicon-aligned. Similarity is not causal proof; unknown event time/location stays unknown. Candidate comparison is capped at 100 recent same-type mentions, so older matches may be missed. Different damage counts remain observations/conflicts, never a summed total.

See [architecture](docs/architecture.md), [operations](docs/operations.md), and [dataset audit](docs/datasets.md).

## Report and slides

- [Report (PDF, Spanish)](reports/NCrisis-Final-Report.pdf), with its [LaTeX source](reports/NCrisis-Final-Report.tex) and a [Markdown version](reports/NCrisis-Final-Report.md).
- [Diagram guide (PDF, Spanish)](reports/NCrisis-Diagramas.pdf): 13 diagrams covering architecture, responsibilities, inputs, model training concepts, local calibration and inference. The [editable diagrams](reports/diagramas.tex) are shared by the report, [guide](reports/NCrisis-Diagramas.tex) and slides.
- [Slides (PDF, Spanish)](reports/NCrisis-Presentacion.pdf) and [speaker notes](reports/NCrisis-Notas-Orador.pdf), with their [Beamer source](reports/presentacion/presentacion.tex). The ten-minute talk follows a [synthetic Puno example](reports/evidence/assistant-puno.json) and examines the [Peruvian results](reports/evidence/indeci-evaluation.json). Pages 22–29 are for questions.
- [Speaker view (HTML, Spanish)](reports/NCrisis-Prompter.html): timed script with an adjustable 10-minute countdown split by slide, a separate audience window for the projector, and a recorded app demo on page 14. It is a single file that works offline. The text comes from the notes in the Beamer source; [`guion.json`](reports/presentacion/prompter/guion.json) holds timing and demo steps.
- The numbers and captures come from [`reports/evidence/v2-evidence.json`](reports/evidence/v2-evidence.json), recorded from a live USGS/GDACS session on 2026-12-14, and from the calibration evidence [`link-calibration.json`](reports/evidence/link-calibration.json) and [`jev-calibration-dsm.json`](reports/evidence/jev-calibration-dsm.json).

Rebuild offline with XeLaTeX. The report needs an installed copy of Times New Roman; the slides bundle Montserrat. The slides and notes use `latexmk` with TeX Live packages (fontspec, fontawesome5, pgfplots, tcolorbox):

```sh
sh scripts/build-latex-report.sh
(cd reports && xelatex -no-shell-escape -halt-on-error NCrisis-Diagramas.tex)
sh scripts/build-latex-slides.sh
python3 scripts/build-prompter.py  # after the slides; needs pdftoppm (Poppler)
```

The Unit I report, which covered the Jev/Ollama provider work, is in git history (commit `bd7d7e7`). `reports/evidence/verification.json` keeps its historical ledger.
