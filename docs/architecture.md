# Preserve evidence before consolidating incidents

NCrisis separates source versions, atomic mentions, claims, candidate relations, and human decisions. One SQLite ledger survives server restarts; background execution is intentionally process-local.

## Module map

| Module | Responsibility |
|---|---|
| `ingestion.py` | CSV/JSONL bounds, typed source normalization, HumSet metadata mapping |
| `nlp.py` | Bilingual lexical candidates, literal spans, conservative type/text/place/time scoring |
| `store.py` | WAL SQLite, source identity, provenance, claims, relations, version-guarded review history |
| `providers.py` | Baseline, disabled-by-user Ollama and allowlisted TypeSafe/Vercel SystemOne REST |
| `jobs.py` | Two workers / four active-or-queued jobs, persisted truthful counters |
| `evaluation.py` | Metrics against user-supplied gold, plus separate [COEN-INDECI checks](datasets.md#coen-indeci-evaluation) using report metadata for extraction and citation chains for linking |
| `sources.py` | On-demand USGS, GDACS, ReliefWeb and COEN-INDECI connectors with bounded fixed-host HTTP; COEN-INDECI PDFs are read with pypdf |
| `api.py` | Loopback/same-origin boundary, API schemas, atomic import, static serving |
| `static/` | Accessible responsive workbench; no third-party runtime/CDN dependency |

## Data flow

`source → validation spool → atomic ledger insertion → queued analysis → atomic mentions/claims → bounded candidate links → human decision → evidence-preserving incident group → export`

Source identity is namespace + source ID + version, never a CSV row number. Text SHA-256 is retained. Separate source namespaces retain independent provenance even when text is identical. Publication/reception/event timestamps are separate, and HumSet `created_at` remains annotation metadata.

## Deliberate tradeoffs

- **SQLite vs distributed queue:** one local process, simple rollback and inspectable evidence. WAL and independent connections permit concurrent reads. Source imports are all-or-nothing transactions after full validation; large imports can hold a write lock. Restart marks unfinished jobs interrupted, not magically resumed.
- **Lexicon vs general NER:** deterministic spans, modest offline dependencies and testable behavior; incomplete multilingual coverage and ambiguous sentence-level claims. No general extraction accuracy is asserted. Declared unsupported baseline languages become explicit retryable outcomes; unknown-language lexical execution makes no language-detection or zero-event relevance claim.
- **Fixed candidates vs free model output:** Ollama/Jev may accept or reject baseline evidence IDs, never invent source offsets. This bounds hallucinated spans but cannot add missed events. Jev's discrete classifier contract is respected: typed `noul` answers are numeric probabilities; whole-document abstention retains unresolved probabilities rather than silently accepting or dropping events. Candidate probabilities, thresholds, safe usage/cost and HTTP-success status persist per call, not shared provider mutable state. Atomic abstention is a domain-policy outcome distinct from transport failure.
- **Conservative review vs automated fusion:** even strong links stay uncertain until reviewed. Pair metrics score candidate recommendations, not automatic production merges. Source quantities are retained, not added.
- **100-candidate blocking vs full-corpus recall:** indexed event-type blocking bounds new-document work; old incidents may be missed. No quadratic full-corpus pass or exhaustive recall claim.
- **Single-origin UI vs separate frontend stack:** no build pipeline, duplicate server or permissive CORS; plain semantic DOM and SVG expose actual data.

## Security boundary

The service binds loopback; request Host must be loopback, mutation Origin must match its exact HTTP origin, and mutations require an unpredictable per-process session token. CSP excludes inline scripts/CDN dependencies. User text enters the DOM only as text nodes. File names are labels only, not disk paths; provider origins are fixed server configuration. Ollama defaults disabled and makes no health/inference requests in that state. Jev permits only two literal HTTPS endpoints: direct TypeSafe and Vercel compatibility. Endpoint-specific credentials never fall back; URL variants and redirects are refused. Provider errors and traces omit response bodies, prompts and secrets.

This boundary protects against incidental browser cross-origin attacks, not a hostile local process or shared-user production environment. No multi-user identity or granular role system is claimed.
