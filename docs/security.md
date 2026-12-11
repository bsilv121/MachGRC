# Security notes

MachGRC starts from the QuickTrust code base. A review of that code found the problems below; each is fixed here and covered by a regression test in `backend/tests/test_security_hardening.py`.

| Issue in the baseline | Fix |
|---|---|
| A tenant `admin` could call `POST /tenants/provision`, which created a `super_admin` user; `super_admin` bypasses the org check — i.e. cross-tenant takeover | Platform operations require `PlatformAdmin` (`super_admin` only). Provisioned tenant users are `admin`. `super_admin` can no longer be assigned through the API; role fields are validated; admins cannot demote themselves or modify platform admins |
| File upload/download/delete did not verify the org in the URL, accepted any bucket, and allowed SVG (stored XSS) | Org membership + role enforced, bucket fixed server-side, strict `org_id/` key prefix, SVG removed |
| Auditor-token list/revoke ignored the organization (IDOR) | Audit ownership verified |
| Integration credentials were stored in plaintext and returned by the API | Fernet-encrypted at rest (key derived from `SECRET_KEY`), write-only in the API (`has_credentials`) |
| Collectors silently fell back to hard-coded mock data and stored it as collected evidence; the evidence agent wrote `"status": "compliant"` records | Collectors raise on failure. Sample data needs `ALLOW_MOCK_COLLECTORS=true`, is flagged `mock`/"NOT EVIDENCE" and never saved as evidence. The evidence agent only creates *pending requests* |
| `verify_tenant_isolation` always returned `isolated: true` | Real checks for orphaned rows and cross-tenant references |
| Committed Keycloak client secret and `admin123` users, hard-coded `changeme123` temp password, Docker socket + Traefik dashboard exposed | Secrets from `.env` (compose fails if unset), forced password change, random temporary passwords, Traefik removed |
| Password-grant `/auth/token`, `aud` not verified, JWKS cached forever | Endpoint removed; `azp` checked; 10-minute JWKS cache with refresh on unknown key |
| No way to log in on a fresh install (no user rows, no `org_id` claim) | `/auth/me` returns role and org; `seeds.bootstrap` links Keycloak users |
| `/health/ready` returned 200 when the DB was down; 4 uvicorn workers each ran the scheduler; new monitoring rules never scheduled | 503 on failure; single worker; scheduler resyncs on rule changes |
| Hand-written migrations used `varchar(36)` ids while models use native `UUID` on PostgreSQL; `asyncpg` was not a dependency | Single dialect-correct baseline migration; `asyncpg` added |
| Tests ran as `super_admin` only, and six test files used a fixture that did not exist | Tests exercise real roles and cross-tenant access; fixture added |

## Uploads

Files are validated by extension **and** magic bytes (PDF `%PDF-`, DOCX zip with `word/document.xml`, PNG, JPEG), size-limited (`MAX_UPLOAD_MB`), de-duplicated by SHA-256 per organization, stored under `<org_id>/…` keys with sanitized names, and served with `nosniff` and a restrictive CSP. DOCX zip-bomb and PDF page-count limits apply. Encrypted or corrupt files are reported, never crash the pipeline.

## Deploying

* Set `APP_ENV=production`, a random `SECRET_KEY` (32+ chars) and Keycloak secrets. The API refuses to start if `SECRET_KEY` is weak, `DEV_AUTH_BYPASS` or `ALLOW_MOCK_COLLECTORS` is on.
* Put TLS in front of Keycloak, the API and the web app. The sample realm uses `sslRequired: external`; the compose file binds every port to localhost.
* Keep Keycloak's `machgrc-api` service account limited to user management.
