"""End-to-end: select frameworks -> import documents -> map -> assess -> score -> POA&M / SSP / score report."""

import io

import pytest

from tests.conftest import acting_as
from tests.test_document_ingest import make_docx, make_pdf, make_png

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

POLICY = [
    "Access Control Policy. Purpose: this policy limits information system access to authorized users, processes "
    "acting on behalf of authorized users, and devices. Least privilege is enforced and user accounts are reviewed.",
    "Multi-factor authentication is required for all privileged accounts and for all remote network access.",
    "Failed logon attempts are limited: accounts lock after five unsuccessful attempts. Sessions lock after 15 "
    "minutes of inactivity.",
    "Passwords must be at least 14 characters and are stored only as salted cryptographic hashes.",
]
EVIDENCE_TEXT = ("Identity provider configuration export: multi-factor authentication enforced for all administrators; "
                 "account lockout threshold 5 failed logon attempts; session timeout 15 minutes inactivity.")


def base(org):
    return f"/api/v1/organizations/{org}"


async def select(client, org, fw_id, provision=True):
    r = await client.put(f"{base(org)}/compliance/frameworks/{fw_id}", json={"selected": True, "provision_controls": provision})
    assert r.status_code == 200, r.text
    return r.json()


async def upload(client, org, name, data, mime, **form):
    files = {"file": (name, data, mime)}
    return await client.post(f"{base(org)}/documents?wait=true", files=files, data=form)


@pytest.mark.asyncio
async def test_framework_catalog_lists_selectable_frameworks(client, test_org, seeded):
    r = await client.get(f"{base(test_org)}/compliance/frameworks")
    assert r.status_code == 200
    by_name = {f["name"]: f for f in r.json()}
    assert by_name["CMMC 2.0 Level 2"]["requirement_count"] == 110
    assert by_name["CMMC 2.0 Level 1"]["requirement_count"] == 17
    assert not by_name["CMMC 2.0 Level 2"]["selected"]


@pytest.mark.asyncio
async def test_selecting_framework_provisions_one_control_per_requirement(client, test_org, seeded):
    result = await select(client, test_org, seeded["CMMC 2.0 Level 2"])
    assert result["controls_created"] == 110
    again = await select(client, test_org, seeded["CMMC 2.0 Level 2"])
    assert again["controls_created"] == 0  # idempotent
    controls = await client.get(f"{base(test_org)}/controls?framework_id={seeded['CMMC 2.0 Level 2']}&page_size=100")
    assert controls.json()["total"] == 110
    other = await client.get(f"{base(test_org)}/controls?framework_id={seeded['SOC 2 Type II']}")
    assert other.json()["total"] == 0


@pytest.mark.asyncio
async def test_import_docx_maps_and_confirming_creates_evidence(client, test_org, seeded):
    fw = seeded["CMMC 2.0 Level 2"]
    await select(client, test_org, fw)
    r = await upload(client, test_org, "Access_Control_Policy.docx", make_docx(POLICY), DOCX)
    assert r.status_code == 201, r.text
    doc = r.json()
    assert doc["status"] == "processed" and doc["doc_type"] == "policy"
    assert doc["extraction_method"] == "docx" and doc["word_count"] > 40
    assert doc["mapping_counts"]["suggested"] >= 4
    assert any("Pipeline complete" in e["message"] for e in doc["processing_log"])

    maps = (await client.get(f"{base(test_org)}/documents/{doc['id']}/mappings")).json()
    codes = {m["requirement_code"] for m in maps}
    assert {"AC.L2-3.1.1", "IA.L2-3.5.3", "AC.L2-3.1.8"} <= codes, sorted(codes)
    top = maps[0]
    assert top["control_id"] and top["excerpts"] and top["status"] == "suggested"

    confirmed = await client.patch(f"{base(test_org)}/mappings/{top['id']}", json={"action": "confirm"})
    assert confirmed.status_code == 200 and confirmed.json()["evidence_id"]
    evidence = await client.get(f"{base(test_org)}/evidence?control_id={top['control_id']}")
    items = evidence.json()["items"]
    assert any(e["collector"] == "document_import" and e["status"] == "collected" for e in items)

    rejected = await client.patch(f"{base(test_org)}/mappings/{top['id']}", json={"action": "reject"})
    assert rejected.json()["status"] == "rejected" and rejected.json()["evidence_id"] is None
    items = (await client.get(f"{base(test_org)}/evidence?control_id={top['control_id']}")).json()["items"]
    assert not any(e["collector"] == "document_import" for e in items)


@pytest.mark.asyncio
async def test_import_pdf_and_png_formats(client, test_org, seeded):
    await select(client, test_org, seeded["CMMC 2.0 Level 2"])
    pdf = await upload(client, test_org, "policy.pdf", make_pdf(["Multi-factor authentication is required for all remote access.\nPasswords are hashed."]), "application/pdf")
    assert pdf.status_code == 201 and pdf.json()["status"] == "processed" and pdf.json()["page_count"] == 1

    png = await upload(client, test_org, "idp-screenshot.png", make_png("MFA enforced for all admins"), "image/png")
    assert png.status_code == 201
    assert png.json()["doc_type"] == "evidence"
    assert png.json()["status"] in ("processed", "needs_ocr")  # depends on whether Tesseract is installed
    if png.json()["status"] == "needs_ocr":
        assert "OCR" in png.json()["extraction_error"]


@pytest.mark.asyncio
async def test_upload_rejections_and_duplicates(client, test_org, seeded):
    bad_type = await upload(client, test_org, "notes.txt", b"hello", "text/plain")
    assert bad_type.status_code == 400
    fake = await upload(client, test_org, "fake.pdf", b"MZ not a pdf", "application/pdf")
    assert fake.status_code == 400
    data = make_docx(POLICY)
    assert (await upload(client, test_org, "a.docx", data, DOCX)).status_code == 201
    dup = await upload(client, test_org, "b.docx", data, DOCX)
    assert dup.status_code == 409 and "already imported" in dup.json()["detail"]


@pytest.mark.asyncio
async def test_full_cmmc_l2_assessment_scoring_and_deliverables(client, test_org, seeded):
    fw = seeded["CMMC 2.0 Level 2"]
    await select(client, test_org, fw)

    # policy + evidence for the same requirements -> evidence-based suggestion of "met"
    await upload(client, test_org, "Access_Control_Policy.docx", make_docx(POLICY), DOCX, doc_type="policy")
    ev = await upload(client, test_org, "idp-export.docx", make_docx([EVIDENCE_TEXT]), DOCX, doc_type="evidence")
    assert ev.status_code == 201
    confirm = await client.post(f"{base(test_org)}/mappings/bulk", json={"action": "confirm", "min_score": 0.0})
    assert confirm.status_code == 200 and "confirmed" in confirm.json()["message"]

    assessment = (await client.get(f"{base(test_org)}/compliance/frameworks/{fw}/assessment")).json()
    assert assessment["score"]["method"] == "sprs"
    reqs = {r["code"]: r for d in assessment["domains"] for r in d["requirements"]}
    assert len(reqs) == 110
    # nothing is accepted automatically: all unassessed -> scored not met
    assert assessment["score"]["sprs"]["score"] == 110 - 313
    assert reqs["IA.L2-3.5.3"]["suggested_status"] == "met"
    assert reqs["IA.L2-3.5.3"]["confirmed_documents"]

    projected = (await client.get(f"{base(test_org)}/compliance/frameworks/{fw}/score?include_suggestions=true")).json()
    assert projected["sprs"]["score"] > 110 - 313 and projected["suggested_count"] > 0

    accepted = await client.post(f"{base(test_org)}/compliance/frameworks/{fw}/accept-suggestions")
    assert accepted.status_code == 200
    manual = await client.put(
        f"{base(test_org)}/compliance/frameworks/{fw}/requirements/{reqs['CA.L2-3.12.4']['requirement_id']}",
        json={"status": "met", "implementation_statement": "SSP maintained by the security officer.", "responsible_role": "ISSO"},
    )
    assert manual.status_code == 200 and manual.json()["status"] == "met"

    profile = await client.put(f"{base(test_org)}/compliance/system-profile", json={
        "system_name": "Acme CUI Enclave", "system_owner": "Jane Doe", "data_types": "CUI",
        "boundary_description": "Azure GCC High tenant and managed endpoints.",
        "roles": [{"role": "ISSO", "name": "Sam Lee", "responsibilities": "Runs the security program"}],
    })
    assert profile.status_code == 200

    # ---- POA&M -----------------------------------------------------------------------------
    poam = await client.get(f"{base(test_org)}/compliance/frameworks/{fw}/poam")
    assert poam.status_code == 200
    items = poam.json()["items"]
    assert items and all(i["status"] == "open" for i in items)
    assert any(i["poam_eligible"] is False for i in items)  # 5-point gaps are not POA&M-eligible
    assert all(i["requirement_code"] and i["milestones"] for i in items)

    patched = await client.patch(f"{base(test_org)}/compliance/poam/{items[0]['id']}", json={
        "responsible_party": "IT Manager", "status": "in_progress", "scheduled_completion": "2027-03-01"})
    assert patched.status_code == 200

    # ---- Deliverables --------------------------------------------------------------------------
    async def export(kind, fmt, **extra):
        r = await client.post(f"{base(test_org)}/deliverables", json={"kind": kind, "framework_id": fw, "format": fmt, **extra})
        assert r.status_code == 201, r.text
        d = await client.get(f"{base(test_org)}/deliverables/{r.json()['id']}/download")
        assert d.status_code == 200
        return d

    ssp_pdf = await export("ssp", "pdf")
    assert ssp_pdf.content.startswith(b"%PDF") and ssp_pdf.headers["content-type"] == "application/pdf"
    ssp_docx = await export("ssp", "docx")
    import docx
    text = "\n".join(p.text for p in docx.Document(io.BytesIO(ssp_docx.content)).paragraphs)
    table_text = " ".join(c.text for t in docx.Document(io.BytesIO(ssp_docx.content)).tables for row in t.rows for c in row.cells)
    assert "System Security Plan" in text and "Acme CUI Enclave" in table_text
    assert "AC.L2-3.1.1" in table_text and "SSP maintained by the security officer" in table_text

    poam_xlsx = await export("poam", "xlsx")
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(poam_xlsx.content))
    ws = wb["POA&M"]
    header_row = next(r for r in ws.iter_rows(values_only=True) if r and r[0] == "POA&M Item #")
    assert "Weakness / Deficiency" in header_row and "Scheduled Completion" in header_row
    assert ws.max_row > 10
    assert (await export("poam", "csv")).content.startswith(b"\xef\xbb\xbfPOA&M Item")
    assert (await export("poam", "pdf")).content.startswith(b"%PDF")
    assert (await export("poam", "docx")).content[:2] == b"PK"

    score_pdf = await export("score_report", "pdf")
    assert score_pdf.content.startswith(b"%PDF")
    score_json = (await export("score_report", "json")).json()
    assert score_json["method"] == "sprs" and score_json["sprs"]["score"] == score_json["sprs"]["max_score"] - score_json["sprs"]["total_deducted"]
    assert (await export("score_report", "docx")).content[:2] == b"PK"
    assert b"Requirement" in (await export("score_report", "csv")).content

    listing = await client.get(f"{base(test_org)}/deliverables")
    assert listing.json()["total"] >= 8
    bad = await client.post(f"{base(test_org)}/deliverables", json={"kind": "ssp", "framework_id": fw, "format": "xlsx"})
    assert bad.status_code == 400


@pytest.mark.asyncio
async def test_level1_poam_can_be_generated_but_every_item_is_flagged_ineligible(client, test_org, seeded):
    fw = seeded["CMMC 2.0 Level 1"]
    await select(client, test_org, fw)

    # nothing assessed yet -> there is simply nothing to plan (not a rule violation)
    empty = await client.post(f"{base(test_org)}/deliverables", json={"kind": "poam", "framework_id": fw, "format": "pdf"})
    assert empty.status_code == 409 and "no open gaps" in empty.json()["detail"].lower()

    assessment = (await client.get(f"{base(test_org)}/compliance/frameworks/{fw}/assessment")).json()
    reqs = [r for d in assessment["domains"] for r in d["requirements"]]
    for req in reqs[:2]:
        r = await client.put(f"{base(test_org)}/compliance/frameworks/{fw}/requirements/{req['requirement_id']}", json={"status": "not_met"})
        assert r.status_code == 200

    poam = await client.get(f"{base(test_org)}/compliance/frameworks/{fw}/poam")
    assert poam.status_code == 200
    items = poam.json()["items"]
    assert len(items) == 2 and all(i["poam_eligible"] is False for i in items)

    exports = {}
    for fmt in ("pdf", "docx", "xlsx", "csv"):
        export = await client.post(f"{base(test_org)}/deliverables", json={"kind": "poam", "framework_id": fw, "format": fmt})
        assert export.status_code == 201, export.text
        exports[fmt] = export.json()["id"]

    import io
    from openpyxl import load_workbook

    xlsx = await client.get(f"{base(test_org)}/deliverables/{exports['xlsx']}/download")
    ws = load_workbook(io.BytesIO(xlsx.content))["POA&M"]
    rows = list(ws.iter_rows(values_only=True))
    header = next(r for r in rows if r and r[0] == "POA&M Item #")
    col = header.index("Eligible for POA&M (CMMC)")
    data_rows = [r for r in rows[rows.index(header) + 1:] if r and isinstance(r[0], int)]
    assert len(data_rows) == 2 and all(str(r[col]).startswith("NO") for r in data_rows)
    pdf = await client.get(f"{base(test_org)}/deliverables/{exports['pdf']}/download")
    assert pdf.content.startswith(b"%PDF")

    # generating a POA&M does not change the Level 1 determination
    score = (await client.get(f"{base(test_org)}/compliance/frameworks/{fw}/score")).json()
    assert score["method"] == "pass_fail" and not score["level1"]["all_met"] and len(score["level1"]["unmet"]) == 17

@pytest.mark.asyncio
async def test_deliverables_require_selected_framework_and_assessment(client, test_org, seeded):
    fw = seeded["SOC 2 Type II"]
    r = await client.post(f"{base(test_org)}/deliverables", json={"kind": "ssp", "framework_id": fw, "format": "pdf"})
    assert r.status_code == 400 and "not been selected" in r.json()["detail"]
    await select(client, test_org, fw)
    empty = await client.post(f"{base(test_org)}/deliverables", json={"kind": "score_report", "framework_id": fw, "format": "pdf"})
    assert empty.status_code == 409 and "Nothing has been assessed" in empty.json()["detail"]
    ok = await client.post(f"{base(test_org)}/deliverables", json={"kind": "ssp", "framework_id": fw, "format": "pdf"})
    assert ok.status_code == 201  # an SSP can be generated (and flags the gaps) for any selected framework


@pytest.mark.asyncio
async def test_weighted_score_for_soc2(client, test_org, seeded):
    fw = seeded["SOC 2 Type II"]
    await select(client, test_org, fw)
    assessment = (await client.get(f"{base(test_org)}/compliance/frameworks/{fw}/assessment")).json()
    first = assessment["domains"][0]["requirements"][0]
    await client.put(f"{base(test_org)}/compliance/frameworks/{fw}/requirements/{first['requirement_id']}", json={"status": "met"})
    score = (await client.get(f"{base(test_org)}/compliance/frameworks/{fw}/score")).json()
    assert score["method"] == "weighted" and score["counts"]["met"] == 1 and 0 < score["score_pct"] < 10


@pytest.mark.asyncio
async def test_delete_document_removes_file_and_evidence(client, test_org, seeded):
    from app.core import filestore

    await select(client, test_org, seeded["CMMC 2.0 Level 2"])
    doc = (await upload(client, test_org, "p.docx", make_docx(POLICY), DOCX)).json()
    await client.post(f"{base(test_org)}/mappings/bulk", json={"action": "confirm", "document_id": doc["id"]})
    stats = (await client.get(f"{base(test_org)}/documents/stats")).json()
    assert stats["mappings"]["confirmed"] > 0
    dl = await client.get(f"{base(test_org)}/documents/{doc['id']}/download")
    assert dl.status_code == 200 and dl.content[:2] == b"PK"
    assert (await client.delete(f"{base(test_org)}/documents/{doc['id']}")).status_code == 204
    assert (await client.get(f"{base(test_org)}/documents/{doc['id']}")).status_code == 404
    assert not any(filestore.exists(k) for k in [f"{test_org}/documents/{doc['id']}_p.docx"])
    stats = (await client.get(f"{base(test_org)}/documents/stats")).json()
    assert stats["total"] == 0 and stats["mappings"]["confirmed"] == 0


@pytest.mark.asyncio
async def test_documents_rbac_and_tenant_isolation(client, test_org, seeded):
    await select(client, test_org, seeded["CMMC 2.0 Level 2"])
    doc = (await upload(client, test_org, "p.docx", make_docx(POLICY), DOCX)).json()
    other = (await client.post("/api/v1/organizations", json={"name": "Other Org", "slug": "other-org"})).json()["id"]

    # org members
    with acting_as("employee", test_org):
        assert (await client.get(f"{base(test_org)}/documents")).status_code == 200
        r = await client.post(f"{base(test_org)}/documents", files={"file": ("x.docx", make_docx(["hi there"]), DOCX)})
        assert r.status_code == 403  # employees cannot import
    with acting_as("control_owner", test_org):
        r = await client.post(f"{base(test_org)}/documents", files={"file": ("x.docx", make_docx(["owner doc"]), DOCX)})
        assert r.status_code == 201  # control owners can import
        assert (await client.patch(f"{base(test_org)}/mappings/{doc['id']}", json={"action": "confirm"})).status_code == 403
        assert (await client.post(f"{base(test_org)}/deliverables", json={"kind": "ssp", "framework_id": seeded["CMMC 2.0 Level 2"], "format": "pdf"})).status_code == 403
    with acting_as("auditor_external", test_org):
        assert (await client.get(f"{base(test_org)}/documents")).status_code == 403
    with acting_as("executive", test_org):
        assert (await client.get(f"{base(test_org)}/compliance/overview")).status_code == 200

    # a member of another organization sees nothing of ours
    with acting_as("admin", other):
        assert (await client.get(f"{base(test_org)}/documents")).status_code == 403
        assert (await client.get(f"{base(test_org)}/documents/{doc['id']}/download")).status_code == 403
    # even the platform admin cannot read a document through another org's path
    assert (await client.get(f"{base(other)}/documents/{doc['id']}")).status_code == 404
    assert (await client.get(f"{base(other)}/documents/{doc['id']}/download")).status_code == 404


@pytest.mark.asyncio
async def test_overview_reports_selected_frameworks(client, test_org, seeded):
    await select(client, test_org, seeded["CMMC 2.0 Level 2"])
    await select(client, test_org, seeded["CMMC 2.0 Level 1"])
    data = (await client.get(f"{base(test_org)}/compliance/overview")).json()
    names = {f["name"] for f in data["frameworks"]}
    assert names == {"CMMC 2.0 Level 2", "CMMC 2.0 Level 1"}
    l2 = next(f for f in data["frameworks"] if f["name"] == "CMMC 2.0 Level 2")
    assert l2["sprs"] == 110 - 313 and l2["level1_met"] is None
    assert data["documents"]["total"] == 0


@pytest.mark.asyncio
async def test_document_list_filters_by_one_or_several_types(client, test_org, seeded):
    """The Policies page lists policy+procedure files and the Evidence page lists evidence+other."""
    await select(client, test_org, seeded["CMMC 2.0 Level 2"])
    await upload(client, test_org, "pol.docx", make_docx(POLICY), DOCX, doc_type="policy")
    await upload(client, test_org, "proc.docx", make_docx(["Step 1: create the account. Step 2: review access."]), DOCX, doc_type="procedure")
    await upload(client, test_org, "shot.png", make_png("MFA enforced"), "image/png", doc_type="evidence")
    await upload(client, test_org, "misc.docx", make_docx(["Network diagram notes for the boundary."]), DOCX, doc_type="other")

    async def names(types):
        r = await client.get(f"{base(test_org)}/documents", params={"doc_type": types})
        return sorted(d["filename"] for d in r.json()["items"])

    assert await names("policy,procedure") == ["pol.docx", "proc.docx"]
    assert await names("evidence,other") == ["misc.docx", "shot.png"]
    assert await names("procedure") == ["proc.docx"]
    assert len(await names("")) == 4