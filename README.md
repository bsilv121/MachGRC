# MachGRC

**Agentic GRC platform.** *(v0.1.2-alpha - pre-release; expect rough edges.)* Import your policies, procedures and evidence; MachGRC reads them (OCR included), maps them to the requirements of the frameworks you select, and produces the **SSP**, **POA&M** and **score report** — mapped to the right controls.

Built on the open-source [QuickTrust](https://github.com/rahuliitk/quicktrust) platform (AGPL-3.0). All of QuickTrust's modules are kept (controls, policies, risks, incidents, vendors, training, access reviews, monitoring, questionnaires, trust center, audits, AI agents, integrations); MachGRC adds document import, evidence mapping, assessment, scoring and deliverable generation, a new agent-console UI, and a set of security fixes (see [docs/security.md](docs/security.md)).

## What's new in MachGRC

| Capability | Details |
|---|---|
| **Preloaded frameworks** | HIPAA Security Rule · PCI DSS v4.0 · ISO/IEC 27001 · SOC 2 Type II · **CMMC 2.0 Level 1** (17 practices, FAR 52.204-21) · **CMMC 2.0 Level 2** (all 110 NIST SP 800-171 Rev. 2 requirements, with DoD Assessment Methodology point values) |
| **Document import** | PDF, DOCX, PNG, JPEG. Text extraction (OCR for scans and images via Tesseract), automatic classification (policy / procedure / evidence), summary and keywords |
| **Evidence mapping** | Each passage is scored against every requirement of the frameworks you selected (concept-aware keyword matching, explicit citation detection such as `AC.L2-3.1.1` or `§164.312(a)(1)`, optional LLM verification). Results are **suggestions** — a reviewer confirms them, and only then do they become evidence on the control |
| **Assessment & scoring** | Per-requirement status (met / partially met / not met / N/A). CMMC L2 → **SPRS** (110 to −203) and Level 2 eligibility; CMMC L1 → pass/fail; others → weighted compliance %. Unassessed requirements are scored as *not met* |
| **SSP** | System Security Plan built from your system profile, assessment statuses, implementation statements and linked evidence — DOCX / PDF / JSON |
| **POA&M** | Generated from gaps with milestones and owners, CMMC eligibility is flagged per item (ineligible items are still tracked; Level 1 plans are marked internal-only) — XLSX / CSV / PDF / DOCX / JSON |
| **Score report** | Summary, domain scores, SPRS deductions, open gaps, methodology — PDF / DOCX / JSON / CSV |
| **UI** | Dark "agent console" interface (PentAGI / ARTEX style): mission-control dashboard, analysis pipeline log, mapping review queue, assessment workspace |

## Quick start

### 1. Local development (no Keycloak)

Requires Python 3.12+, Node 20+ with pnpm, and (optional but recommended) [Tesseract OCR](https://github.com/tesseract-ocr/tesseract) for scanned PDFs and image evidence.

```bash
# Backend — http://localhost:8000  (Swagger at /docs)
cd backend
pip install -e ".[dev]"
cp ../.env.example .env        # then set: APP_ENV=development, DEV_AUTH_BYPASS=true, SECRET_KEY=<random>
python -m seeds.run_seeds      # loads the six frameworks + template libraries
uvicorn app.main:app --reload

# Frontend — http://localhost:3000 (new terminal)
cd frontend
pnpm install
NEXT_PUBLIC_AUTH_DISABLED=true pnpm dev
```

`DEV_AUTH_BYPASS` authenticates every request as a seeded platform admin. It only works when `APP_ENV=development`, and the API refuses to start in any other environment with it enabled.

### 2. Docker Compose with Keycloak SSO

```bash
cp .env.example .env           # replace every CHANGE_ME (see below)
docker compose up -d --build
docker compose exec api python -m seeds.run_seeds
docker compose exec api python -m seeds.bootstrap     # creates the demo org and links the sample Keycloak users
```

Open http://localhost:3000 and sign in as `admin@machgrc.local` (platform admin) or `manager@machgrc.local` (compliance manager) with the `DEMO_USER_PASSWORD` you set — Keycloak asks you to change it at first login.

Generate secrets (PowerShell): `[Convert]::ToBase64String((1..36 | % { Get-Random -Max 256 }) -as [byte[]])`

For hot reload: `docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build` (uses the dev auth bypass, no Keycloak login).

To link your own Keycloak user: `python -m seeds.bootstrap --org "Acme Defense" --email me@acme.com --keycloak-id <sub> --role admin`.

## How to use it

1. **Assessments → select frameworks.** Selecting a framework creates one control per requirement.
2. **Policies / Evidence → imported files tab:** import policies and procedures (Policies page) and evidence files (Evidence page). Watch the analysis log; each file gets a type, summary and mapping suggestions.
3. **Mapping Queue → confirm or reject** suggestions. Confirming creates evidence on the mapped control, with the file hash and excerpt.
4. **Assessments → assess** each requirement (or accept the evidence-based suggestions you agree with) and write implementation statements.
5. **System Profile** — describe the system boundary, roles and interconnections for the SSP.
6. **Results:** generate the SSP, POA&M and score report.

## Configuration

See [.env.example](.env.example). Notable settings:

| Variable | Purpose |
|---|---|
| `SECRET_KEY` | 32+ random characters; encrypts stored integration credentials. The API refuses to start in production with a weak value |
| `OPENAI_API_KEY` / `LITELLM_MODEL` | Optional. Enables LLM verification of mapping candidates and image transcription when Tesseract is unavailable. Any LiteLLM provider works |
| `FILESTORE_DIR` | Where imported documents and generated deliverables are stored (a Docker volume in Compose) |
| `ALLOW_MOCK_COLLECTORS` | Dev only. Integration collectors fail loudly instead of returning invented data; set to `true` to get *clearly labelled* sample data |

## Architecture

| Component | Technology |
|---|---|
| Frontend | Next.js 15, React 19, Tailwind v4, TanStack Query |
| Backend | FastAPI, Python 3.12, SQLAlchemy 2.0 async |
| Database | PostgreSQL 16 (SQLite for local dev) |
| Auth | Keycloak 26 (OIDC / PKCE); roles are authorized from MachGRC's own `users` table |
| Document analysis | pypdf, python-docx, Pillow, pypdfium2, Tesseract; built-in mapping engine |
| Exports | python-docx, ReportLab, openpyxl |
| Agents | LangGraph + LiteLLM (inherited QuickTrust agents) |

See [docs/architecture.md](docs/architecture.md), [docs/scoring.md](docs/scoring.md) and [docs/security.md](docs/security.md).

## Tests

```bash
cd backend && pytest -q          # unit + API + end-to-end tests
cd frontend && pnpm exec tsc --noEmit
```

## Important limitations

- Mapping is decision support. It cannot judge whether a control is *effective*; a qualified person must confirm every mapping and assessment.
- SPRS point values and the CMMC POA&M eligibility rules are encoded from the DoD Assessment Methodology and 32 CFR 170.21. **Verify them against the current published versions before submitting a score or relying on a conditional status.**
- Generated SSP statements marked "auto-drafted" must be reviewed and approved by the system owner.
- This software does not constitute a CMMC assessment or certification.

## License

[GNU AGPL v3](LICENSE), inherited from QuickTrust.
