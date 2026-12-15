# NCrisis Peru: COEN-INDECI reports in Spanish

Objective: bring the project back to the NCrisis-PE proposal scope ("Reportes textuales en español sobre emergencias y desastres en el Perú") by adding the COEN-INDECI complementary reports as a live source, and measure extraction and linking on them. Branch `feat/ncrisis-platform`. Delivery: work-unit commits, push on request. Test runner: `uv run pytest -q`.

## Specs

- **S1 Source.** User chose option 1: "Volver al alcance: sumar una fuente en español del Perú, por ejemplo los reportes del COEN-INDECI". Add a no-key source `indeci` that lists the latest complementary reports through the public WordPress media API of portal.indeci.gob.pe, downloads each PDF from that fixed host (no redirects, size and time bounded), extracts its text with pypdf and stores the narrative (title, occurrence description, contextual information) verbatim in Spanish. Department, province, district, occurrence time, report number and sequence ("Reporte N.º k") are source metadata, never NLP extraction. A failed fetch inserts nothing; malformed reports are counted, not repaired.
- **S2 Extraction measured (assumption, derived from proposal P4).** Using the location table of each report as a distant label, report how often the extractor finds the district, province and department named in the narrative, and whether the event type matches the report title. This is the first extraction metric on real Spanish text; it is labeled as distant supervision, not human annotation.
- **S3 Linking measured (assumption, derived from proposal P6).** Reports that share the same emergency title and occurrence date are the same incident (the COEN numbers them "Reporte N.º 1, 2, ..."). Measure whether linking puts an earlier report of the same emergency first, as was done for USGS-GDACS.
- **S4 Documentation.** README, docs, report and slides describe the Peruvian source and its measured results; the presentation states which proposal parts remain pending (P5 prioritization, P8 relations, model comparison).

## Tasks

| ID | Specs | Route | Status | Evidence |
| --- | --- | --- | --- | --- |
| T1 | S1 | inline | done | tests/test_indeci.py (RED: collection error, then 4 layout variants RED); live: 30/30 synced, 120 parsed 119, 117 full location, 77/79 sequences cite the earlier report |
| T2 | S2 | inline | done | tests/test_spanish_admin.py (5 rules RED, 2 previous-behavior GREEN), tests/test_indeci_eval.py; held-out test: type 47→116/116, district 0→91.6%, province 0→93.8%, department 0→23.5%; differential 236 workspace docs unchanged |
| T3 | S3 | inline | pending | |
| T4 | S4 | inline | pending | |

## Log

- L1 (2026-12-15, user, verbatim): "la app esta actualizada? nuestro proyecto esta respetando la idea? o nos desviamos demasiado de la idea principal? que yo sepa tenia que ver con sms" — then "1".
- L2: The proposal (~/Downloads/NCrisis PE.pdf, Sept 2026) never mentions SMS; scope is "SOLO TEXTO · ESPAÑOL · PERÚ", sources COEN-INDECI reports (main text source), SINPAD (no free text), HumSet, CrisisMMD. Missing today: Peruvian Spanish data, P5 prioritization, P8 relations, UBIGEO hierarchy, model comparison.
- L3: `GET https://portal.indeci.gob.pe/wp-json/wp/v2/media?search=REPORTE-COMPLEMENTARIO&per_page=5&orderby=date&order=desc` returned JSON without a key (X-WP-Total 89,732), newest report N.º 17439 of 2026-12-15 07:50. The server sends an invalid HTTP/2 upgrade header: curl needs `--http1.1`; urllib uses HTTP/1.1. robots.txt redirects to gob.pe. PDFs are Word exports (4-5 pages, 0.35-0.62 MB) with extractable text; pypdf 7.4.0 keeps header, title, description and the location row in reading order. Dependency choice: pypdf (pure Python, BSD-3, works on Windows) over the poppler `pdftotext` binary.
- L4: Live checks (2026-12-15). Sync of the 30 newest reports: 30 inserted, 0 rejected, 10.5 s. Parse of 120 reports: 119 parsed; the failure (17399) had source typos "14/12//2026" and "DISTRITO DEL", now handled. Province comes only from the location row or the damage table ("PROV. X"); 9 of 30 had glued cells before that fallback. Headings are matched by name because reports misnumber them (17410 "5. ACCIONES") and use "FUENTE" (17430). 17403 and 17405 cite no earlier report in their own text: correct as parsed. Event time "00:00 horas" in 17410 is what the source states. USGS (109) and GDACS (100) still sync after the HTTP helper refactor.
- L5: Verifier on dcb1365: S1 pass, no blockers (190 tests; frozen install; USGS/GDACS and http_json identical to baseline; 30/30 live). Advisory fixed: upload URLs with dot segments (also %2e%2e), query or fragment are refused (_indeci_upload, test added).
- L6: S2 extended (assumption, derived from proposal P4): besides measuring, Spanish administrative place patterns and Peruvian hazard words were added, written only from the development half (newest 120 reports, 17321-17589) and measured on the held-out older half (13001-17320). Cached 240 reports (4 unreadable PDFs). Before (dcb1365 extractor) on test: type 47/116, places 0%. After: type 116/116 (23 with a second type), district 109/119, province 106/113, department 28/119. Hazard mapping: heavy rain, hail, snowfall, strong wind -> storm; derrumbe, desprendimiento, aluvion -> landslide; desborde -> flood. Differential: extract() output identical for all 236 existing workspace documents (USGS, GDACS, user).
