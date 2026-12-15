# Dataset audit and evidence boundaries

No large real corpus is bundled or silently downloaded. NCrisis accepts audited local files and keeps source annotations separate from incident-level gold.

## Sources

| Source | Verified schema / purpose | Current integration boundary |
|---|---|---|
| USGS earthquakes (live, on demand) | M4.5+ past 7 days GeoJSON; title, type, time, coordinates | Public domain; text is a short title, so location/time come from the source, not NLP |
| GDACS alerts (live, on demand) | Current multi-hazard alerts GeoJSON; description, alert level, country, centroid | GDACS terms; short formulaic descriptions |
| ReliefWeb reports (live, needs approved appname) | Latest 25 reports, title + Markdown body, primary country, language | Per-report source terms; no coordinates |
| COEN-INDECI complementary reports (live, on demand, Peru) | Latest 30 PDF reports in Spanish; narrative (title, facts, context), occurrence and report time (UTC-5), department/province/district, report number, sequence and cited earlier reports | Public reports of the Peruvian State; no coordinates. Text read with pypdf; scanned pages would yield no text. Checked on 120 live reports (2026-12-15): 119 parsed, 117 with full location |
| Test-only synthetic | `tests/fixtures.py`, `tests/data/pe-es-challenge-v1.json` | Never loaded by the app; lexicon-aligned, checks plumbing only |
| [HumSet official dataset](https://huggingface.co/datasets/nlp-thedeep/humset) | `entry_id`, `lead_id`, `project_id`, `excerpt`, `document`, `lang`, `n_tokens`, `project_title`, `created_at`, `sectors`, `pillars_1d`, `pillars_2d`, `subpillars_1d`, `subpillars_2d` | Local schema adapter; sector/pillar labels remain metadata, not event/incident gold |
| User generic CSV/JSONL | Required text; stable namespace/source ID/version; optional language/timestamps/country/coordinates/metadata | Source rights and independent gold quality remain user's responsibility |

HumSet `document` URLs are provenance metadata; the service never fetches arbitrary URLs. `created_at` is not verified emergency time and is not mapped to `event_time`. Consult the [official dataset card](https://huggingface.co/datasets/nlp-thedeep/humset) for licence and permitted uses before redistributing excerpts. No claim is made that public availability authorizes unrestricted use.

## COEN-INDECI evaluation

The [archived experiment](../reports/evidence/indeci-evaluation.json) is separate from the live PDF parsing check above. The newer 120 report numbers (17321–17589) informed the Spanish rules. The older 120 (13001–17320) were held out. These are ranges, not consecutive IDs.

| Test target | Reference field | Found / labeled |
|---|---|---:|
| Expected hazard | Title mapped to the six supported types | 116/116 |
| District | Title | 109/119 |
| Province | Location table or damage table | 106/113 |
| Department | Title | 28/119 |

Extraction sees the description and context only. Four titles fell outside the taxonomy. In 23 cases the extractor also found other types. Extra detections are not penalized, so these counts measure recall against indirect labels, not precision or F1.

Linking includes the title. Reports connected through citations share an incident label, even if their common cited predecessor is missing from the sample. Missing or erroneous citations can distort this reference. Both variants ranked a matching predecessor first in 22/23 eligible queries. At 0.86, adding occurrence time changed strong suggestions from 0 to 31: 26 matched the reference (26/42 positive pairs recovered). Five disagreements give a one-sided 95% upper error bound of 31.0%. Neither variant met the 5% certification criterion on development. Human review remains necessary.

## Limits and reproducibility

Uploads: 32 MiB, 100,000 rows, 30,000 characters per text. These are engineering limits, not observed million-row benchmark evidence. UTF-8/BOM CSV and JSONL are fully validated to a temporary disk spool before atomic insertion. Malformed or contradictory records reject the entire upload.

Built-in experiment: `uv run python -m ncrisis evaluate`. Relevance counts, exact sentence-span precision/recall/F1, first-mention incident pair precision/recall/F1, pair abstention coverage and false recommended merges are computed from matched gold. Undefined denominators produce `null`, never fabricated zero/perfect scores. The pair recommendation score is not a calibrated probability and production merges still require human review.

For uploaded gold use a named JSON object with 1–500 records, unique IDs, text, boolean `relevant`, `event_types`, exact `spans` (`start`, `end`, `event_type`), and optional independently annotated `incident`/`event_time`. Run each provider explicitly on the same frozen annotations. English/Spanish support is lexical. Declared unsupported languages (for example French in HumSet) fail explicitly under the baseline, retain language evidence, and remain retryable. Unknown language does not trigger detection; zero lexicon matches are not evidence of irrelevance or a language prediction.

## Provider contract sources

Jev uses TypeSafe's verified POST `/v1/systemone` contract with `state`, `model`, and typed `questions`. `noul` answers are finite numeric probabilities in [0,1], not booleans. Configurable application thresholds default to accept ≥0.61 and reject only at exactly 0, abstaining in between; they were chosen and checked on human-labeled tweets with `jev-1.14.0` (README, Providers), and the 5% error target was not certified on the test split. Numeric answers classify fixed candidates; this is not free text generation or general NER. See [API](https://docs.typesafe.ai/api), [primitives](https://docs.typesafe.ai/primitives), and [models](https://docs.typesafe.ai/models). Live Jev results (5,069 calls with `jev-1.14.0` through Vercel AI Gateway) are summarized in `reports/evidence/jev-calibration-*.json`.

Ollama uses the official exact [Qwen3 4B Instruct 2507 Q4_K_M tag](https://ollama.com/library/qwen3%3A4b-instruct-2507-q4_K_M). Installed inventory and successful inference must be verified separately on the target machine.
