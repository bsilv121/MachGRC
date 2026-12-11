# Setup

See the [README](../README.md) for the quick start. Additional notes:

## OCR

Scanned PDFs and PNG/JPEG evidence need an OCR engine.

* **Docker**: the API image already includes Tesseract.
* **Windows**: install from https://github.com/UB-Mannheim/tesseract/wiki and add it to `PATH`.
* **macOS**: `brew install tesseract`. **Debian/Ubuntu**: `sudo apt install tesseract-ocr`.

Without Tesseract, image files and scanned PDFs are marked **Needs OCR** (nothing is invented). If `OPENAI_API_KEY` is set, images are transcribed with the configured vision model instead.

## Database migrations

`alembic upgrade head` creates the schema (a single baseline revision). `python -m seeds.run_seeds` creates tables too, for convenience in development.

## Roles

| Role | Can |
|---|---|
| `super_admin` | Everything, across tenants (platform operator) |
| `admin` | Everything inside their organization, including users |
| `compliance_manager` | Select frameworks, confirm mappings, assess, POA&M, generate deliverables |
| `control_owner` | Import documents and evidence |
| `executive`, `auditor_internal` | Read dashboards, assessments, deliverables |
| `employee` | Read documents; training and policy acknowledgment |
| `auditor_external` | Token-based auditor portal only |
