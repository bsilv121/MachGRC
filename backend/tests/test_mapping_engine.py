from uuid import uuid4

import pytest

from app.services.document_ingest import chunk_pages
from app.services.mapping_engine import RequirementRef, map_chunks_to_requirements
from seeds.cmmc_framework import CMMC_L2_FRAMEWORK
from seeds.hipaa_framework import HIPAA_FRAMEWORK

_L2_ID = uuid4()
_HIPAA_ID = uuid4()


def _refs(framework, framework_id, name):
    refs = []
    for domain in framework["domains"]:
        for req in domain["requirements"]:
            refs.append(RequirementRef(
                id=uuid4(), framework_id=framework_id, framework_name=name, code=req["code"],
                title=req["title"], description=req.get("description") or "", domain_name=domain["name"],
            ))
    return refs


@pytest.fixture(scope="module")
def l2_refs():
    return _refs(CMMC_L2_FRAMEWORK, _L2_ID, "CMMC 2.0 Level 2")


def _codes(text, refs, **kw):
    chunks = chunk_pages([{"page": 1, "text": text}])
    results = map_chunks_to_requirements(chunks, refs, **kw)
    by_id = {r.id: r for r in refs}
    return {by_id[c.requirement_id].code.split("-")[-1]: c for c in results}


PASSWORD_POLICY = """
Password Standard. All user passwords must be at least 14 characters long and contain upper case and lower case
letters, numbers and symbols; the system requires that characters change when a new password is created.
Users may not reuse any of their previous 24 passwords. Temporary passwords issued by the help desk must be
changed immediately at first logon. Passwords are stored and transmitted only as salted cryptographic hashes
and are never sent in clear text. Password entry fields obscure the characters as they are typed.
"""

MFA_TEXT = """
Multi-factor authentication (MFA) is required for all administrator accounts, for all local logons to privileged
accounts, and for every remote network connection by any user. We use an authenticator app or hardware token as
the second factor.
"""

INCIDENT_TEXT = """
Incident Response Plan. The security team maintains an operational incident handling capability covering
preparation, detection, analysis, containment, eradication, recovery and user response. All security incidents
are tracked and documented in the ticketing system and reported to internal management and, where required,
to external authorities within 72 hours. The incident response plan is tested annually through a tabletop exercise.
"""


def test_password_policy_maps_to_password_requirements(l2_refs):
    found = _codes(PASSWORD_POLICY, l2_refs)
    expected = {"3.5.7", "3.5.8", "3.5.9", "3.5.10", "3.5.11"}
    assert len(expected & set(found)) >= 4, sorted(found)


def test_mfa_text_maps_to_multifactor_requirement(l2_refs):
    found = _codes(MFA_TEXT, l2_refs)
    assert "3.5.3" in found
    assert found["3.5.3"].score >= 0.4


def test_incident_response_text_maps_to_ir_family(l2_refs):
    found = _codes(INCIDENT_TEXT, l2_refs)
    assert {"3.6.1", "3.6.2", "3.6.3"} <= set(found), sorted(found)


def test_explicit_citation_is_detected_and_boosted(l2_refs):
    text = "This procedure implements NIST SP 800-171 requirement 3.1.8 for lockout after repeated bad entries."
    found = _codes(text, l2_refs)
    assert found["3.1.8"].method == "citation"
    assert found["3.1.8"].confidence in ("high", "medium")


def test_cmmc_practice_id_citation(l2_refs):
    found = _codes("Evidence for AC.L2-3.1.2 is attached to this record.", l2_refs, min_score=0.1)
    assert found["3.1.2"].method == "citation"


def test_bare_version_like_numbers_are_not_citations(l2_refs):
    found = _codes("Release notes for version 3.1.1 of the cafeteria menu planner.", l2_refs)
    assert "3.1.1" not in found or found["3.1.1"].method != "citation"


def test_unrelated_text_yields_no_mappings(l2_refs):
    text = "Preheat the oven to 350 degrees and whisk the eggs with sugar until the batter is smooth and pale yellow."
    assert _codes(text, l2_refs) == {}


def test_excerpts_include_page_and_text(l2_refs):
    chunks = chunk_pages([{"page": 3, "text": MFA_TEXT}])
    results = map_chunks_to_requirements(chunks, l2_refs)
    top = results[0]
    assert top.excerpts[0]["page"] == 3 and "authenticat" in top.excerpts[0]["text"].lower()
    assert top.rationale


def test_results_are_capped_and_sorted(l2_refs):
    chunks = chunk_pages([{"page": 1, "text": PASSWORD_POLICY + MFA_TEXT + INCIDENT_TEXT}])
    results = map_chunks_to_requirements(chunks, l2_refs, max_results=5)
    assert len(results) == 5
    assert [r.score for r in results] == sorted((r.score for r in results), reverse=True)


def test_works_across_frameworks_hipaa():
    refs = _refs(HIPAA_FRAMEWORK, _HIPAA_ID, "HIPAA Security Rule")
    text = ("All workforce members complete annual security awareness training, including phishing and malicious "
            "software protection. Terminated employees have access to ePHI systems revoked immediately.")
    chunks = chunk_pages([{"page": 1, "text": text}])
    results = map_chunks_to_requirements(chunks, refs)
    codes = {next(r.code for r in refs if r.id == c.requirement_id) for c in results}
    assert any("164.308(a)(5)" in c for c in codes), codes
    assert any("164.308(a)(3)" in c for c in codes), codes
