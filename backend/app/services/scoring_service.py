"""Compliance scoring.

* CMMC 2.0 Level 2  -> SPRS score per the DoD Assessment Methodology (110 down to -203)
* CMMC 2.0 Level 1  -> pass / fail (all 17 practices must be MET; no POA&M allowed)
* everything else   -> weighted compliance percentage (met = 1, partially met = 0.5)

Requirements that are ``not_assessed`` are scored as NOT met (conservative) and reported separately,
so an incomplete assessment can never look better than it is.
"""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.framework import Framework
from app.services import assessment_service

SPRS_MAX = 110
SPRS_MIN = -203
CONDITIONAL_MIN_SCORE = 88  # 80% of 110 (32 CFR 170.21)

UNMET = ("not_met", "not_assessed")


def framework_kind(framework: Framework) -> str:
    name = framework.name.lower()
    if name.startswith("cmmc 2.0 level 2"):
        return "cmmc_l2"
    if name.startswith("cmmc 2.0 level 1"):
        return "cmmc_l1"
    return "weighted"


def _nist_id(row: dict) -> str:
    return (row.get("meta") or {}).get("nist_id") or ""


def deduction_for(row: dict) -> int:
    """SPRS deduction for a requirement given its effective status."""
    points = row.get("point_value") or 0
    status = row["effective_status"]
    if status in ("met", "not_applicable") or points <= 0:
        return 0
    if status == "partially_met":
        partial = (row.get("meta") or {}).get("partial_deduction")
        return partial if partial else points
    return points


def poam_eligible(row: dict) -> bool:
    """Whether an unmet Level 2 requirement may sit on a POA&M for a conditional status."""
    meta = row.get("meta") or {}
    if meta.get("poam_prohibited"):
        return False
    status = row["effective_status"]
    if status in ("met", "not_applicable"):
        return True
    points = row.get("point_value") or 0
    if points <= 1:
        return True
    # The one exception: encryption implemented but not FIPS-validated (SC.L2-3.13.11, scored 3)
    return _nist_id(row) == "3.13.11" and status == "partially_met"


def _band(pct: float) -> str:
    if pct >= 90:
        return "Strong"
    if pct >= 70:
        return "Moderate"
    if pct >= 50:
        return "At risk"
    return "Critical gap"


def _weight(row: dict, kind: str) -> float:
    if kind == "cmmc_l2":
        return float(row.get("point_value") or 0) or 0.0
    return float(row.get("point_value") or 1)


def compute_score(framework: Framework, rows: list[dict], include_suggestions: bool = False) -> dict:
    kind = framework_kind(framework)
    counts = {"met": 0, "partially_met": 0, "not_met": 0, "not_applicable": 0, "not_assessed": 0}
    for row in rows:
        counts[row["effective_status"]] = counts.get(row["effective_status"], 0) + 1

    total = len(rows)
    applicable = total - counts["not_applicable"]
    assessed = total - counts["not_assessed"]

    # ---- weighted compliance (used by every framework) --------------------------------
    earned = possible = 0.0
    for row in rows:
        status = row["effective_status"]
        if status == "not_applicable":
            continue
        weight = _weight(row, kind) or 1.0
        possible += weight
        earned += weight * {"met": 1.0, "partially_met": 0.5}.get(status, 0.0)
    score_pct = round(earned / possible * 100, 1) if possible else 0.0

    # ---- per domain ---------------------------------------------------------------------
    domains: dict[str, dict] = {}
    for row in rows:
        d = domains.setdefault(row["domain_code"], {
            "code": row["domain_code"], "name": row["domain_name"], "total": 0, "met": 0,
            "partially_met": 0, "not_met": 0, "not_applicable": 0, "not_assessed": 0,
            "_earned": 0.0, "_possible": 0.0,
        })
        d["total"] += 1
        d[row["effective_status"]] += 1
        if row["effective_status"] != "not_applicable":
            w = _weight(row, kind) or 1.0
            d["_possible"] += w
            d["_earned"] += w * {"met": 1.0, "partially_met": 0.5}.get(row["effective_status"], 0.0)
    domain_scores = []
    for d in domains.values():
        pct = round(d.pop("_earned") / d["_possible"] * 100, 1) if d["_possible"] else 0.0
        d.pop("_possible")
        d["score_pct"] = pct
        domain_scores.append(d)

    gaps = [
        {
            "requirement_id": r["requirement_id"], "code": r["code"], "title": r["title"],
            "domain": r["domain_name"], "status": r["effective_status"], "point_value": r["point_value"],
            "deduction": deduction_for(r) if kind == "cmmc_l2" else None,
            "evidence_count": len(r["confirmed_documents"]) + r["evidence_count"],
        }
        for r in rows if r["effective_status"] in ("not_met", "partially_met", "not_assessed")
    ]
    gaps.sort(key=lambda g: (-(g["deduction"] or g["point_value"] or 0), g["code"]))

    human = sum(1 for r in rows if r["status_source"] == "assessed")
    result: dict = {
        "framework": {"id": framework.id, "name": framework.name, "version": framework.version,
                      "category": framework.category},
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "method": {"cmmc_l2": "sprs", "cmmc_l1": "pass_fail"}.get(kind, "weighted"),
        "include_suggestions": include_suggestions,
        "total_requirements": total,
        "applicable_requirements": applicable,
        "counts": counts,
        "assessed_count": assessed,
        "assessed_pct": round(assessed / total * 100, 1) if total else 0.0,
        "human_assessed_count": human,
        "suggested_count": sum(1 for r in rows if r["status_source"] == "suggested"),
        "score_pct": score_pct,
        "rating": _band(score_pct),
        "domain_scores": sorted(domain_scores, key=lambda d: d["code"]),
        "gaps": gaps,
        "caveats": [],
    }
    if counts["not_assessed"]:
        result["caveats"].append(
            f"{counts['not_assessed']} requirement(s) have not been assessed and are scored as NOT met."
        )
    if include_suggestions and result["suggested_count"]:
        result["caveats"].append(
            f"{result['suggested_count']} status(es) are evidence-based suggestions that no reviewer has accepted yet."
        )

    if kind == "cmmc_l2":
        result["sprs"] = _sprs(rows, result)
    elif kind == "cmmc_l1":
        unmet = [r for r in rows if r["effective_status"] not in ("met", "not_applicable")]
        result["level1"] = {
            "practices_total": total,
            "practices_met": counts["met"] + counts["not_applicable"],
            "all_met": not unmet,
            "status": "Level 1 requirements met — eligible for annual self-assessment affirmation"
            if not unmet else "Level 1 not met — every practice must be MET (no POA&M is allowed at Level 1)",
            "unmet": [{"code": r["code"], "title": r["title"], "status": r["effective_status"]} for r in unmet],
        }
    return result


def _sprs(rows: list[dict], result: dict) -> dict:
    deductions = [
        {"code": r["code"], "title": r["title"], "status": r["effective_status"],
         "point_value": r["point_value"], "deduction": deduction_for(r)}
        for r in rows if deduction_for(r) > 0
    ]
    score = SPRS_MAX - sum(d["deduction"] for d in deductions)

    ssp_row = next((r for r in rows if _nist_id(r) == "3.12.4"), None)
    ssp_in_place = bool(ssp_row and ssp_row["effective_status"] in ("met", "not_applicable"))

    unmet_rows = [r for r in rows if r["effective_status"] not in ("met", "not_applicable")]
    blockers = [
        {"code": r["code"], "title": r["title"], "status": r["effective_status"], "point_value": r["point_value"],
         "reason": "Explicitly prohibited on a POA&M" if (r.get("meta") or {}).get("poam_prohibited")
         else "Point value greater than 1"}
        for r in unmet_rows if not poam_eligible(r)
    ]
    all_met = not unmet_rows
    if all_met and ssp_in_place:
        status = "Final Level 2 eligible — all 110 requirements MET"
        tier = "final"
    elif score >= CONDITIONAL_MIN_SCORE and not blockers and ssp_in_place:
        status = "Conditional Level 2 eligible — remaining requirements must be closed within 180 days via POA&M"
        tier = "conditional"
    else:
        tier = "not_eligible"
        reasons = []
        if not ssp_in_place:
            reasons.append("no System Security Plan (CA.L2-3.12.4) is in place")
        if score < CONDITIONAL_MIN_SCORE:
            reasons.append(f"score {score} is below the {CONDITIONAL_MIN_SCORE}-point conditional minimum")
        if blockers:
            reasons.append(f"{len(blockers)} unmet requirement(s) cannot be placed on a POA&M")
        status = "Not eligible for Level 2 status: " + "; ".join(reasons)

    return {
        "score": score,
        "max_score": SPRS_MAX,
        "min_score": SPRS_MIN,
        "scoreable": ssp_in_place,
        "ssp_in_place": ssp_in_place,
        "deductions": sorted(deductions, key=lambda d: (-d["deduction"], d["code"])),
        "total_deducted": SPRS_MAX - score,
        "level2_tier": tier,
        "level2_status": status,
        "poam_allowed": tier == "conditional",
        "poam_blockers": blockers,
        "conditional_min_score": CONDITIONAL_MIN_SCORE,
        "note": ("Without an SSP the assessment cannot be scored (DoD Assessment Methodology); "
                 "the value shown is the arithmetic result only.") if not ssp_in_place else None,
    }


async def score_framework(
    db: AsyncSession, org_id: UUID, framework_id: UUID, include_suggestions: bool = False
) -> dict:
    framework = await assessment_service.require_selected(db, org_id, framework_id)
    rows = await assessment_service.build_assessment_rows(db, org_id, framework_id, include_suggestions)
    return compute_score(framework, rows, include_suggestions)
