# Architecture

```
Browser (Next.js) ──► FastAPI ──► PostgreSQL / SQLite
        │                │  ├─► File store  (documents, generated deliverables)
        │                │  ├─► Redis       (optional cache)
        └─► Keycloak ◄───┘  └─► LLM via LiteLLM (optional)
```

## Document → evidence pipeline

```
upload ──► validate ──► extract ──► classify ──► chunk ──► map ──► review ──► evidence
          (type+magic)  PDF text      policy /     ~140-word  score vs      confirm /   Evidence row
                        DOCX          procedure /  passages   every          reject      on the control
                        PNG/JPEG→OCR  evidence                 requirement
                        scanned PDF→OCR
```

* `services/document_ingest.py` — validation, extraction, OCR, classification, summary, chunking. Never invents text: unreadable files become `needs_ocr` / `failed` with an explanation.
* `services/mapping_engine.py` — concept-aware scoring (≈50 security concepts: MFA, encryption, logging, …), IDF-weighted term coverage blended with TF-IDF cosine, explicit-citation boost, optional LLM verification. Output is `DocumentMapping(status=suggested)`.
* `services/document_service.py` — orchestrates the pipeline (background task; a step log is stored on the document and shown in the UI), mapping review and evidence creation.

## Assessment → deliverables

* `services/assessment_service.py` — framework selection, control provisioning, per-requirement rows (status, linked documents, controls, evidence).
* `services/scoring_service.py` — SPRS / pass-fail / weighted scoring and CMMC eligibility ([scoring.md](scoring.md)).
* `services/poam_service.py` — POA&M items from gaps (user edits preserved, closed when a requirement is met, not allowed at CMMC L1).
* `services/deliverable_service.py` — builds neutral document blocks, `services/exporters.py` renders DOCX / PDF / XLSX / CSV / JSON. Output is stored in the file store and recorded as a `Report`.

## Data model (new)

`documents`, `document_mappings`, `org_frameworks`, `requirement_assessments`, `poam_items`, `system_profiles`. `framework_requirements` gained `point_value` and `meta` (scoring weight, CMMC level, POA&M rules).

## Multi-tenancy

Every org-scoped route depends on `VerifiedOrgId` (the URL org must be the caller's org unless the caller is a platform admin) and every query filters on `org_id`. File keys carry the org prefix and are verified before any read or delete.

## Frontend

Next.js app router. `(dashboard)/layout.tsx` guards the session and renders the sidebar/top bar. Data access is through typed React Query hooks (`hooks/use-machgrc.ts`). Theme tokens live in `app/globals.css`; reusable console widgets (terminal log, score ring, status pills, dropzone) are in `components/console`.
