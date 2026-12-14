# NCrisis international NLP platform

## Objective
Deliver a local-first, international emergency-report NLP web application with traceable extraction, incident linking, consolidation, human review, Ollama and Jev adapters, reproducible tests, and an evidence-based final project report.

## Authorization and boundaries
- User authorized full implementation, testing, launching Ollama with the previously proposed Qwen3-4B-Instruct-2507 model, a visual web interface, and final documentation with real captures, charts, and tables.
- User authorized GPT-6.1 Sol (high effort) for implementation; GPT-6 Luna (max effort) remains the research worker.
- Work locally only; no push, publication, remote execution, or paid API calls until exact credentials and scope are provided.
- The user subsequently supplied a Vercel AI Gateway key and authorized Jev inference at `https://ai-gateway.vercel.sh/typesafe/v1/systemone` with model `typesafe-ai/jev`. The key is stored only in ignored local `.env` with mode 0600; never record it in this document, artifacts, logs or commits. Mock tests never prove live-provider success.
- The user explicitly forbids any further Ollama use. Preserve historical real-model evidence, but disable new inference and inventory calls in application configuration. Do not stop the existing unowned Ollama service.
- Preserve `.atl/` and the original external LaTeX. Bind the application to loopback and keep secrets server-side.
- Technical artifacts use English. Reports must distinguish synthetic fixtures, real source samples, and actual measured results.

## Decisions
- Architecture: Python/FastAPI, SQLite, server-served HTML/CSS/JavaScript; separate domain, ingestion, NLP, providers, persistence, evaluation, and UI.
- One bounded writer at a time. Independent verification follows implementation; native RDD remains user-controlled.
- Delivery strategy: `single-pr` as a local coherent application with reviewable work-unit commits; no PR is authorized. Forecast: approximately 3,000-5,000 authored changed lines, generated artifacts excluded. The line estimate is advisory, not a correctness limit.
- Start with bilingual English/Spanish deterministic controls. Model outputs and broad disaster IDs are never incident-level gold labels.
- Unknown geographic or event-time information remains unknown. Publication, reception, annotation, and event timestamps are distinct.

## Acceptance criteria
- Import validated CSV/JSONL and source-specific HumSet records, preserving stable source IDs, licenses, raw text, and offsets; reject malformed and over-limit input safely.
- Extract atomic event mentions, location/time/damage/need evidence; handle multiple events per document and uncertainty without fabricated precision.
- Link candidates with semantic/type/time/place signals, expose abstention, and consolidate claims without destructive conflict resolution or double-counting.
- Provide persistence, pagination, analysis jobs, provider health, incident/evidence views, manual review, export, and evaluation in an accessible responsive UI.
- Ollama integration selects the verified requested model; Jev uses verified official request/response contracts with safe errors and no browser-visible key.
- Tests cover domain, ingestion, persistence, provider failures, security boundaries, API flows, and browser journeys. Real Ollama proof is recorded separately.
- Report includes reproducible procedure, architecture, dataset audit, actual screenshots/charts/tables, measured checks, limitations, and final independent architectural findings.

## Tasks and routes
- [ ] T01 — Establish scaffold, schema, ingestion, domain extraction/linking/fusion and deterministic tests. Route: delegated; trigger: new logic across multiple files. Checks: `uv run pytest -q` with observed test-first RED/GREEN where meaningful.
- [ ] T02 — Implement secure API, persistence operations, job processing, provider contracts, evaluation, and import/export. Route: delegated; trigger: multiple modules and provider boundaries. Checks: full backend/API tests; explicit failure tests; real provider checks separately.
- [ ] T03 — Build the complete responsive web interface and browser journeys. Route: delegated; trigger: frontend state/behavior across multiple files. Checks: Playwright desktop/mobile flows, keyboard/error/empty/loading states, actual screenshots and visual inspection.
- [ ] T04 — Prepare local dependencies and launch/verify Ollama and the application. Route: delegated execution; trigger: installs/model downloads/native processes. Checks: model inventory, real inference, health, restart/persistence and exact launch commands. External cache/network writes need native approval.
- [ ] T05 — Independently verify and correct corroborated defects, then perform native review as applicable. Route: independent delegated verifier plus parent spot check. Checks: tests, browser, security/provenance, provider contracts, honest scientific evidence.
- [ ] T06 — Produce concise final Markdown/PDF report with real figures/captures and measured evaluation; render and inspect the PDF. Route: delegated; trigger: evidence collection and multiple report artifacts. Checks: PDF render/text extraction, references, screenshot provenance, documented limitations.
- [ ] T07 — Support strictly allowlisted direct TypeSafe / Vercel Gateway routing, endpoint-specific credentials, safe billing evidence, and explicit Ollama-disable behavior. Route: delegated; trigger: accepted user scope change across provider/API/UI/test/docs modules. Checks: transport-only RED/GREEN tests; independent bounded real Gateway request; refreshed browser captures and report. No further real Ollama calls.

## Verification policy
Deterministic behavior changes use observed RED → GREEN → REFACTOR when a runnable test and clear expected outcome exist. No invented RED or full-suite pass. Source-mutating normalization precedes native review freeze. Non-applicable, failed, skipped, and blocked checks are recorded explicitly.

## Progress and evidence
- Exploration: repository initially has no commits or application scaffold; `.atl/` is untracked and preserved.
- Available: Python 3.11, Node 24, uv, pytest, Ollama CLI, Poppler PDF rendering tools. Runtime package/model/browser availability still requires installation and verification.
- RDD: on by default. Initial planning commit provides a passive repository baseline before active work-unit assessments.
- Engram mirror: PENDING. Runtime has not supplied an authoritative registered session identity; attributed writes are prohibited. No substitute session will be created.
- Work-unit commits: none yet.
- Running authored line count: 0.
- T01/T02 implementation and T03 independent verification observed: 65 backend tests and 4 clean-database Playwright journeys passed; parent spot check passed 65 tests in 2.47s. Source checks passed. Findings in labels, deterministic conflict selection and exact-page pagination were corrected.
- T04 historical proof: requested Qwen model installed; direct runtime smoke and two application English/Spanish jobs succeeded. Runtime smoke also revealed a families-versus-persons error; no general extraction-accuracy claim. Subsequent user prohibition ends further Ollama use.
- Real source QA: 10 HumSet rows imported through the actual adapter; source labels preserved, unknown event times retained. This is not a full corpus scan or incident gold.
- T06 prior report: 12 pages, 11 actual app/source captures and 3 diagrams/charts; rendered, inspected and byte-reproducible. Reopened because T07 invalidates old Jev-unconfigured/current-provider sections. Prior report is retained until refreshed proof.
- T05 must be refreshed after T07. Native RDD candidate has not been frozen; no review consent or approved receipt is implied.
- Final academic report revision: LaTeX/XeLaTeX, 10 pages, user-selected Google Sans/Montserrat/Raleway embedded from 12 bundled official font faces with manifests and licenses. Document audit verified cover/repository, nine sections, seven image files, actual evidence, no missing assets or layout/font errors. Added verified runtime versions, extraction example with original offsets, explicit metric definitions/non-independent synthetic spans, and personal-data limits. Delivery ZIP compiled independently after extraction without network access. Audit: `reports/evidence/report-review.json`. No further Ollama access occurred.

## Next step
Complete and independently verify T07 without any new Ollama use; refresh the report, record coherent work-unit commits, and enter native review only through returned transitions and human candidate consent.
