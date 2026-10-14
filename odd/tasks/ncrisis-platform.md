# NCrisis international NLP platform

## Objective
Deliver a local-first, international emergency-report NLP web application with traceable extraction, incident linking, consolidation, human review, Ollama and Jev adapters, reproducible tests, and an evidence-based final project report.

## Authorization and boundaries
- User authorized full implementation, testing, launching Ollama with the previously proposed Qwen3-4B-Instruct-2507 model, a visual web interface, and final documentation with real captures, charts, and tables.
- User authorized GPT-6.1 Sol (high effort) for implementation; GPT-6 Luna (max effort) remains the research worker.
- Work locally only; no push, publication, remote execution, or paid API calls until exact credentials and scope are provided.
- Jev integration must remain visibly unconfigured until the user supplies a key. Mock tests never prove live-provider success.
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

## Verification policy
Deterministic behavior changes use observed RED → GREEN → REFACTOR when a runnable test and clear expected outcome exist. No invented RED or full-suite pass. Source-mutating normalization precedes native review freeze. Non-applicable, failed, skipped, and blocked checks are recorded explicitly.

## Progress and evidence
- Exploration: repository initially has no commits or application scaffold; `.atl/` is untracked and preserved.
- Available: Python 3.11, Node 24, uv, pytest, Ollama CLI, Poppler PDF rendering tools. Runtime package/model/browser availability still requires installation and verification.
- RDD: on by default. Initial planning commit provides a passive repository baseline before active work-unit assessments.
- Engram mirror: PENDING. Runtime has not supplied an authoritative registered session identity; attributed writes are prohibited. No substitute session will be created.
- Work-unit commits: none yet.
- Running authored line count: 0.

## Next step
Commit this structurally verified passive planning baseline on the feature branch, then delegate T01/T02 to the authorized bounded writer with exact edit surfaces and verification commands.
