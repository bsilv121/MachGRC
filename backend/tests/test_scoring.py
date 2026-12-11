from types import SimpleNamespace
from uuid import uuid4

from seeds.cmmc_framework import CMMC_L1_FRAMEWORK, CMMC_L2_FRAMEWORK
from app.services import scoring_service

FW_L2 = SimpleNamespace(id=uuid4(), name="CMMC 2.0 Level 2", version="NIST SP 800-171 Rev. 2", category="Defense / CUI")
FW_L1 = SimpleNamespace(id=uuid4(), name="CMMC 2.0 Level 1", version="FAR 52.204-21", category="Defense / FCI")
FW_OTHER = SimpleNamespace(id=uuid4(), name="HIPAA Security Rule", version="2024", category="Healthcare")


def _rows(framework, default="met", overrides=None):
    overrides = overrides or {}
    rows = []
    for domain in framework["domains"]:
        for req in domain["requirements"]:
            nist = req["meta"]["nist_id"]
            status = overrides.get(nist, default)
            rows.append({
                "requirement_id": uuid4(), "code": req["code"], "title": req["title"],
                "domain_code": domain["code"], "domain_name": domain["name"],
                "point_value": req["point_value"], "meta": req["meta"],
                "effective_status": status, "status_source": "assessed", "status": status,
                "confirmed_documents": [], "evidence_count": 0, "notes": None, "responsible_role": None,
            })
    return rows


def test_all_met_scores_110_and_is_final_eligible():
    result = scoring_service.compute_score(FW_L2, _rows(CMMC_L2_FRAMEWORK))
    sprs = result["sprs"]
    assert sprs["score"] == 110 and sprs["level2_tier"] == "final" and sprs["scoreable"]
    assert result["score_pct"] == 100.0


def test_nothing_assessed_scores_minus_203_and_is_flagged():
    result = scoring_service.compute_score(FW_L2, _rows(CMMC_L2_FRAMEWORK, default="not_assessed"))
    assert result["sprs"]["score"] == 110 - 313
    assert result["sprs"]["scoreable"] is False
    assert result["sprs"]["level2_tier"] == "not_eligible"
    assert any("not been assessed" in c for c in result["caveats"])


def test_single_five_point_gap_deducts_five():
    result = scoring_service.compute_score(FW_L2, _rows(CMMC_L2_FRAMEWORK, overrides={"3.1.1": "not_met"}))
    assert result["sprs"]["score"] == 105
    assert result["sprs"]["level2_tier"] == "not_eligible"  # a 5-point gap cannot sit on a POA&M


def test_partial_deductions_for_mfa_and_fips_encryption():
    rows = _rows(CMMC_L2_FRAMEWORK, overrides={"3.5.3": "partially_met", "3.13.11": "partially_met"})
    assert scoring_service.compute_score(FW_L2, rows)["sprs"]["score"] == 110 - 3 - 3


def test_other_partial_requirements_deduct_full_value():
    rows = _rows(CMMC_L2_FRAMEWORK, overrides={"3.1.12": "partially_met"})
    assert scoring_service.compute_score(FW_L2, rows)["sprs"]["score"] == 105


def test_not_applicable_does_not_deduct():
    rows = _rows(CMMC_L2_FRAMEWORK, overrides={"3.1.18": "not_applicable"})
    assert scoring_service.compute_score(FW_L2, rows)["sprs"]["score"] == 110


def test_conditional_status_with_only_one_point_gaps():
    gaps = {n: "not_met" for n in ("3.1.3", "3.1.4", "3.1.6", "3.1.7")}
    sprs = scoring_service.compute_score(FW_L2, _rows(CMMC_L2_FRAMEWORK, overrides=gaps))["sprs"]
    assert sprs["score"] == 106 and sprs["level2_tier"] == "conditional" and sprs["poam_allowed"]


def test_prohibited_one_point_requirement_blocks_conditional_status():
    sprs = scoring_service.compute_score(FW_L2, _rows(CMMC_L2_FRAMEWORK, overrides={"3.10.3": "not_met"}))["sprs"]
    assert sprs["score"] == 109 and sprs["level2_tier"] == "not_eligible"
    assert sprs["poam_blockers"][0]["code"] == "PE.L2-3.10.3"


def test_fips_exception_allows_poam_only_when_partial():
    partial = scoring_service.compute_score(FW_L2, _rows(CMMC_L2_FRAMEWORK, overrides={"3.13.11": "partially_met"}))["sprs"]
    assert partial["level2_tier"] == "conditional"
    unmet = scoring_service.compute_score(FW_L2, _rows(CMMC_L2_FRAMEWORK, overrides={"3.13.11": "not_met"}))["sprs"]
    assert unmet["level2_tier"] == "not_eligible"


def test_missing_ssp_prevents_scoring_even_with_everything_else_met():
    sprs = scoring_service.compute_score(FW_L2, _rows(CMMC_L2_FRAMEWORK, overrides={"3.12.4": "not_met"}))["sprs"]
    assert sprs["score"] == 110 and sprs["scoreable"] is False and sprs["level2_tier"] == "not_eligible"


def test_conditional_requires_minimum_score_of_88():
    gaps = {n: "not_met" for n in ("3.1.3", "3.1.4", "3.1.6", "3.1.7", "3.1.8", "3.1.9", "3.1.10", "3.1.11",
                                    "3.1.14", "3.1.15", "3.1.21", "3.3.3", "3.3.4", "3.3.6", "3.3.7", "3.3.8",
                                    "3.3.9", "3.4.3", "3.4.4", "3.4.9", "3.5.4", "3.5.5", "3.5.6", "3.5.7")}
    sprs = scoring_service.compute_score(FW_L2, _rows(CMMC_L2_FRAMEWORK, overrides=gaps))["sprs"]
    assert sprs["score"] == 110 - 24
    assert sprs["level2_tier"] == "not_eligible"  # 86 < 88


def test_level1_requires_every_practice_met():
    ok = scoring_service.compute_score(FW_L1, _rows(CMMC_L1_FRAMEWORK))
    assert ok["level1"]["all_met"] and ok["method"] == "pass_fail"
    bad = scoring_service.compute_score(FW_L1, _rows(CMMC_L1_FRAMEWORK, overrides={"3.1.1": "partially_met"}))
    assert not bad["level1"]["all_met"] and bad["level1"]["unmet"][0]["code"] == "AC.L1-3.1.1"


def test_weighted_score_for_other_frameworks():
    rows = _rows(CMMC_L2_FRAMEWORK, default="not_met")
    for row in rows[:10]:
        row["effective_status"] = "met"
        row["point_value"] = None
    for row in rows[10:20]:
        row["effective_status"] = "partially_met"
        row["point_value"] = None
    for row in rows[20:]:
        row["point_value"] = None
    result = scoring_service.compute_score(FW_OTHER, rows)
    assert result["method"] == "weighted"
    assert result["score_pct"] == round((10 + 5) / 110 * 100, 1)
    assert "sprs" not in result


def test_poam_eligibility_helper():
    rows = _rows(CMMC_L2_FRAMEWORK, overrides={"3.1.3": "not_met", "3.1.1": "not_met"})
    by = {r["meta"]["nist_id"]: r for r in rows}
    assert scoring_service.poam_eligible(by["3.1.3"]) is True
    assert scoring_service.poam_eligible(by["3.1.1"]) is False
