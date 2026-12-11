"""Regression tests for the authorization / integrity problems found in the QuickTrust baseline."""

import json
import uuid

import pytest
from sqlalchemy import select

from app.config import get_settings
from app.core.dependencies import get_current_user
from app.main import app
from tests.conftest import acting_as


@pytest.fixture
async def two_orgs(client):
    a = (await client.post("/api/v1/organizations", json={"name": "Org A", "slug": "org-a"})).json()["id"]
    b = (await client.post("/api/v1/organizations", json={"name": "Org B", "slug": "org-b"})).json()["id"]
    return a, b


# ---- privilege escalation ------------------------------------------------------------------

@pytest.mark.asyncio
async def test_tenant_admin_cannot_provision_or_list_tenants(client, two_orgs):
    org_a, _ = two_orgs
    with acting_as("admin", org_a):
        assert (await client.post("/api/v1/tenants/provision", json={"name": "Evil Tenant"})).status_code == 403
        assert (await client.get("/api/v1/tenants")).status_code == 403
        assert (await client.get(f"/api/v1/tenants/{org_a}/isolation-check")).status_code == 403
        assert (await client.post("/api/v1/organizations", json={"name": "X", "slug": "x-org"})).status_code == 403


@pytest.mark.asyncio
async def test_platform_admin_can_provision_and_tenant_admin_is_not_super_admin(client, db):
    resp = await client.post("/api/v1/tenants/provision", json={
        "name": "Acme Defense", "admin_email": "boss@acme.test", "admin_name": "Boss", "admin_keycloak_id": "kc-boss"})
    assert resp.status_code == 201
    assert resp.json()["admin_user"]["role"] == "admin"


@pytest.mark.asyncio
async def test_super_admin_role_cannot_be_assigned_through_the_api(client, two_orgs):
    org_a, _ = two_orgs
    with acting_as("admin", org_a):
        create = await client.post(f"/api/v1/organizations/{org_a}/users",
                                   json={"email": "x@acme.test", "full_name": "X", "role": "super_admin"})
        assert create.status_code == 422
        victim = uuid.uuid4()
        update = await client.patch(f"/api/v1/organizations/{org_a}/users/{victim}", json={"role": "super_admin"})
        assert update.status_code == 422


@pytest.mark.asyncio
async def test_admin_user_creation_returns_random_temporary_password(client, two_orgs, monkeypatch):
    from app.services.keycloak_service import keycloak_service

    async def fake_create_user(**kwargs):
        assert kwargs["temp_password"] != "changeme123" and len(kwargs["temp_password"]) >= 12
        return "kc-new-user"

    async def fake_assign(*args, **kwargs):
        return None

    monkeypatch.setattr(keycloak_service, "create_user", fake_create_user)
    monkeypatch.setattr(keycloak_service, "assign_realm_role", fake_assign)
    org_a, _ = two_orgs
    with acting_as("admin", org_a):
        r = await client.post(f"/api/v1/organizations/{org_a}/users",
                              json={"email": "new@example.com", "full_name": "New Hire", "role": "executive"})
    assert r.status_code == 201
    assert r.json()["role"] == "executive" and len(r.json()["temporary_password"]) >= 12


@pytest.mark.asyncio
async def test_admin_cannot_demote_self_or_touch_platform_admins(client, db, two_orgs):
    from app.models.user import User

    org_a, _ = two_orgs
    platform = User(org_id=uuid.UUID(org_a), keycloak_id="kc-plat", email="p@x.test", full_name="Plat", role="super_admin")
    db.add(platform)
    await db.commit()
    with acting_as("admin", org_a):
        r = await client.patch(f"/api/v1/organizations/{org_a}/users/{platform.id}", json={"role": "employee"})
        assert r.status_code == 403
        assert (await client.delete(f"/api/v1/organizations/{org_a}/users/{platform.id}")).status_code == 403


# ---- tenant isolation -------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_file_endpoints_enforce_org_membership(client, two_orgs):
    org_a, org_b = two_orgs
    files = {"file": ("note.txt", b"secret", "text/plain")}
    with acting_as("compliance_manager", org_a):
        assert (await client.post(f"/api/v1/organizations/{org_b}/files/upload", files=files)).status_code == 403
        path = f"{get_settings().MINIO_BUCKET}/{org_b}/2026-01-01/abc_secret.pdf"
        assert (await client.get(f"/api/v1/organizations/{org_b}/files/abc/download", params={"object_path": path})).status_code == 403
        assert (await client.delete(f"/api/v1/organizations/{org_b}/files/abc", params={"object_path": path})).status_code == 403
    with acting_as("auditor_external", org_a):
        assert (await client.post(f"/api/v1/organizations/{org_a}/files/upload", files=files)).status_code == 403


@pytest.mark.asyncio
async def test_file_download_rejects_foreign_prefix_and_other_buckets(client, two_orgs):
    org_a, org_b = two_orgs
    with acting_as("compliance_manager", org_a):
        foreign = f"{get_settings().MINIO_BUCKET}/{org_b}/x/secret.pdf"
        r = await client.get(f"/api/v1/organizations/{org_a}/files/x/download", params={"object_path": foreign})
        assert r.status_code == 403
        other_bucket = f"some-other-bucket/{org_a}/x/file.pdf"
        r = await client.get(f"/api/v1/organizations/{org_a}/files/x/download", params={"object_path": other_bucket})
        assert r.status_code == 403


@pytest.mark.asyncio
async def test_auditor_token_endpoints_are_scoped_to_the_organization(client, two_orgs):
    org_a, org_b = two_orgs
    audit = (await client.post(f"/api/v1/organizations/{org_b}/audits", json={"title": "B audit"})).json()
    token = (await client.post(f"/api/v1/organizations/{org_b}/audits/{audit['id']}/tokens", json={
        "auditor_email": "aud@x.test", "auditor_name": "Aud", "expires_at": "2099-01-01T00:00:00Z"})).json()
    with acting_as("compliance_manager", org_a):
        assert (await client.get(f"/api/v1/organizations/{org_a}/audits/{audit['id']}/tokens")).status_code == 404
        revoke = await client.delete(f"/api/v1/organizations/{org_a}/audits/{audit['id']}/tokens/{token['id']}")
        assert revoke.status_code == 404
    # and the owner org still works
    with acting_as("compliance_manager", org_b):
        assert (await client.get(f"/api/v1/organizations/{org_b}/audits/{audit['id']}/tokens")).status_code == 200
    portal = await client.get("/api/v1/auditor/portal/overview", headers={"X-Auditor-Token": token["token"]})
    assert portal.status_code == 200


@pytest.mark.asyncio
async def test_isolation_check_detects_real_violations(client, db, two_orgs):
    from app.models.control import Control

    org_a, _ = two_orgs
    clean = (await client.get(f"/api/v1/tenants/{org_a}/isolation-check")).json()
    assert clean["all_isolated"] is True and clean["violations"] == []

    db.add(Control(org_id=uuid.uuid4(), title="orphan control", status="draft"))  # points at no organization
    await db.commit()
    dirty = (await client.get(f"/api/v1/tenants/{org_a}/isolation-check")).json()
    assert dirty["all_isolated"] is False
    assert any("controls" in v["check"] for v in dirty["violations"])


# ---- secrets ---------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_integration_credentials_are_encrypted_and_never_returned(client, db, test_org):
    from app.models.integration import Integration

    secret = json.dumps({"aws_access_key_id": "AKIAEXAMPLE", "aws_secret_access_key": "super-secret-value"})
    r = await client.post(f"/api/v1/organizations/{test_org}/integrations",
                          json={"provider": "aws", "name": "Prod AWS", "credentials_ref": secret})
    assert r.status_code == 201
    body = r.json()
    assert "credentials_ref" not in body and body["has_credentials"] is True
    assert "super-secret-value" not in json.dumps(body)

    listing = await client.get(f"/api/v1/organizations/{test_org}/integrations")
    assert "super-secret-value" not in listing.text

    stored = (await db.execute(select(Integration))).scalars().one()
    assert stored.credentials_ref.startswith("enc:v1:") and "super-secret-value" not in stored.credentials_ref
    from app.core.crypto import decrypt_secret
    assert json.loads(decrypt_secret(stored.credentials_ref))["aws_access_key_id"] == "AKIAEXAMPLE"


def test_crypto_round_trip_and_tamper_detection():
    from app.core.crypto import decrypt_secret, encrypt_secret

    token = encrypt_secret("hello")
    assert token != "hello" and decrypt_secret(token) == "hello"
    assert encrypt_secret(token) == token  # idempotent
    assert decrypt_secret(token[:-4] + "AAAA") is None


# ---- no fabricated evidence ------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_collectors_fail_instead_of_returning_mock_data(monkeypatch):
    from app.collectors.aws_collectors import AwsIamMfaReport
    from app.collectors.base import CollectorError

    monkeypatch.setattr(get_settings(), "ALLOW_MOCK_COLLECTORS", False)
    with pytest.raises(CollectorError):
        await AwsIamMfaReport().collect({}, None)


@pytest.mark.asyncio
async def test_sample_data_is_clearly_flagged_when_explicitly_enabled(monkeypatch):
    from app.collectors.aws_collectors import AwsIamMfaReport

    monkeypatch.setattr(get_settings(), "ALLOW_MOCK_COLLECTORS", True)
    result = await AwsIamMfaReport().collect({}, None)
    assert result["mock"] is True and "NOT EVIDENCE" in result["summary"]


@pytest.mark.asyncio
async def test_failed_collection_marks_job_failed_and_creates_no_evidence(client, db, test_org, monkeypatch):
    from app.models.evidence import Evidence

    monkeypatch.setattr(get_settings(), "ALLOW_MOCK_COLLECTORS", False)
    integ = (await client.post(f"/api/v1/organizations/{test_org}/integrations",
                               json={"provider": "aws", "name": "AWS"})).json()
    job = (await client.post(f"/api/v1/organizations/{test_org}/integrations/{integ['id']}/collect",
                             json={"collector_type": "aws_iam_mfa_report"})).json()
    assert job["status"] == "failed" and "Collection failed" in job["error_message"]
    assert (await db.execute(select(Evidence))).scalars().all() == []


@pytest.mark.asyncio
async def test_evidence_agent_only_requests_evidence_never_asserts_compliance():
    from app.agents.evidence_generation.nodes import generate_evidence_data

    state = {"matched_evidence": [{
        "control_id": str(uuid.uuid4()), "control_title": "MFA", "control_description": "", "template_id": None,
        "template_title": "MFA evidence", "evidence_type": "report", "fields": {}, "collection_method": "manual"}],
        "company_context": {}}
    out = await generate_evidence_data(state, None)
    data = out["generated_evidence"][0]["evidence_data"]
    assert data["state"] == "awaiting_evidence"
    assert "compliant" not in json.dumps(data) and "reviewed_by" not in data


# ---- auth / config ----------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_unauthenticated_requests_are_rejected_without_dev_bypass(client, monkeypatch):
    previous = app.dependency_overrides.pop(get_current_user)
    try:
        monkeypatch.setattr(get_settings(), "DEV_AUTH_BYPASS", False)
        assert (await client.get("/api/v1/auth/me")).status_code == 401
        bad = await client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
        assert bad.status_code == 401
    finally:
        app.dependency_overrides[get_current_user] = previous


@pytest.mark.asyncio
async def test_dev_bypass_only_works_in_development(client, monkeypatch):
    previous = app.dependency_overrides.pop(get_current_user)
    settings = get_settings()
    try:
        monkeypatch.setattr(settings, "DEV_AUTH_BYPASS", True)
        monkeypatch.setattr(settings, "APP_ENV", "development")
        me = await client.get("/api/v1/auth/me")
        assert me.status_code == 200 and me.json()["dev_mode"] is True and me.json()["role"] == "super_admin"
        monkeypatch.setattr(settings, "APP_ENV", "production")
        assert (await client.get("/api/v1/auth/me")).status_code == 401
    finally:
        app.dependency_overrides[get_current_user] = previous


def test_production_refuses_insecure_configuration(monkeypatch):
    from app import main

    settings = get_settings()
    monkeypatch.setattr(settings, "APP_ENV", "production")
    monkeypatch.setattr(settings, "SECRET_KEY", "change-me-in-production")
    monkeypatch.setattr(settings, "DEV_AUTH_BYPASS", True)
    with pytest.raises(RuntimeError, match="Insecure configuration"):
        main._validate_production_settings()
    monkeypatch.setattr(settings, "SECRET_KEY", "x" * 40)
    monkeypatch.setattr(settings, "DEV_AUTH_BYPASS", False)
    main._validate_production_settings()


@pytest.mark.asyncio
async def test_password_grant_endpoint_is_gone(client):
    assert (await client.post("/api/v1/auth/token", json={"username": "a", "password": "b"})).status_code in (404, 405)


@pytest.mark.asyncio
async def test_readiness_returns_503_when_database_is_down(client, monkeypatch):
    import app.core.database as database

    class Broken:
        def __call__(self):
            raise RuntimeError("db down")

    monkeypatch.setattr(database, "async_session", Broken())
    r = await client.get("/health/ready")
    assert r.status_code == 503 and r.json()["status"] == "not_ready"
