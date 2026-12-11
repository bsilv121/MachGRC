from seeds.cmmc_framework import (
    CMMC_L1_FRAMEWORK,
    CMMC_L2_FRAMEWORK,
    PARTIAL_DEDUCTION,
    POAM_PROHIBITED,
)


def _reqs(framework):
    return [r for d in framework["domains"] for r in d["requirements"]]


def test_level2_has_all_110_nist_800_171_requirements():
    reqs = _reqs(CMMC_L2_FRAMEWORK)
    assert len(reqs) == 110
    assert len({r["code"] for r in reqs}) == 110
    assert len(CMMC_L2_FRAMEWORK["domains"]) == 14


def test_level2_family_counts_match_nist_800_171_rev2():
    expected = {"AC": 22, "AT": 3, "AU": 9, "CM": 9, "IA": 11, "IR": 3, "MA": 6, "MP": 9,
                "PS": 2, "PE": 6, "RA": 3, "CA": 4, "SC": 16, "SI": 7}
    actual = {d["code"]: len(d["requirements"]) for d in CMMC_L2_FRAMEWORK["domains"]}
    assert actual == expected


def test_sprs_point_values_total_313():
    """A perfect score is 110 and the minimum is -203, so scored requirements must total 313 points."""
    reqs = _reqs(CMMC_L2_FRAMEWORK)
    assert sum(r["point_value"] for r in reqs) == 313
    assert {r["point_value"] for r in reqs} == {0, 1, 3, 5}
    ssp = next(r for r in reqs if r["code"] == "CA.L2-3.12.4")
    assert ssp["point_value"] == 0


def test_level1_has_17_practices_mapping_to_15_far_requirements():
    reqs = _reqs(CMMC_L1_FRAMEWORK)
    assert len(reqs) == 17
    assert len({r["meta"]["far_reference"] for r in reqs}) == 15
    assert all(r["code"].split("-")[0].endswith("L1") for r in reqs)


def test_level1_is_a_subset_of_level2():
    l2 = {r["meta"]["nist_id"] for r in _reqs(CMMC_L2_FRAMEWORK)}
    l1 = {r["meta"]["nist_id"] for r in _reqs(CMMC_L1_FRAMEWORK)}
    assert l1 < l2


def test_partial_deduction_and_poam_rules_are_wired_into_metadata():
    by_nist = {r["meta"]["nist_id"]: r for r in _reqs(CMMC_L2_FRAMEWORK)}
    for nist_id, deduction in PARTIAL_DEDUCTION.items():
        assert by_nist[nist_id]["meta"]["partial_deduction"] == deduction
    for nist_id in POAM_PROHIBITED:
        assert by_nist[nist_id]["meta"]["poam_prohibited"] is True
    assert by_nist["3.1.1"]["meta"]["poam_prohibited"] is False


def test_every_requirement_has_text():
    for req in _reqs(CMMC_L2_FRAMEWORK) + _reqs(CMMC_L1_FRAMEWORK):
        assert req["title"].strip() and len(req["description"]) > 15
