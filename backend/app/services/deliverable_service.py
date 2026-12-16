"""Generate and store the SSP, POA&M and score report deliverables."""

from __future__ import annotations

import asyncio
import re
from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import filestore
from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.models.assessment import SystemProfile
from app.models.document import Document, DocumentMapping
from app.models.organization import Organization
from app.models.report import Report
from app.models.user import User
from app.services import assessment_service, exporters, poam_service, scoring_service
from app.services.exporters import status_label

KINDS = {
    "ssp": {"label": "System Security Plan", "formats": ("docx", "pdf", "json")},
    "poam": {"label": "Plan of Action & Milestones", "formats": ("xlsx", "csv", "pdf", "docx", "json")},
    "score_report": {"label": "Compliance Score Report", "formats": ("pdf", "docx", "json", "csv")},
}
MEDIA_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "csv": "text/csv; charset=utf-8",
    "json": "application/json",
}


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


async def get_profile(db: AsyncSession, org_id: UUID) -> SystemProfile | None:
    return (await db.execute(select(SystemProfile).where(SystemProfile.org_id == org_id))).scalar_one_or_none()


async def upsert_profile(db: AsyncSession, org_id: UUID, data: dict) -> SystemProfile:
    profile = await get_profile(db, org_id)
    if profile is None:
        profile = SystemProfile(org_id=org_id)
        db.add(profile)
    for key, value in data.items():
        if hasattr(profile, key) and key not in ("id", "org_id"):
            setattr(profile, key, value)
    await db.commit()
    await db.refresh(profile)
    return profile


# --------------------------------------------------------------------------------------
# Content builders
# --------------------------------------------------------------------------------------

def _statement(row: dict, include_suggestions: bool) -> str:
    if row["effective_status"] == "not_applicable":
        return "Not applicable. " + (row.get("notes") or "No justification has been recorded.")
    if row.get("implementation_statement"):
        return row["implementation_statement"]
    if row["confirmed_documents"]:
        doc = row["confirmed_documents"][0]
        excerpt = (doc.get("excerpt") or "").strip()
        text = f"Addressed in “{doc['title']}” ({doc['doc_type']})."
        if excerpt:
            text += f" Excerpt: “{excerpt[:260]}{'…' if len(excerpt) > 260 else ''}”"
        return text + " [Auto-drafted from imported documents — review for accuracy.]"
    if include_suggestions and row["suggested_documents"]:
        return (f"Candidate evidence not yet confirmed: “{row['suggested_documents'][0]['title']}”. "
                "[No reviewer has confirmed this mapping.]")
    return "No implementation statement or supporting evidence has been recorded."


def _evidence_cell(row: dict) -> str:
    lines = []
    for doc in row["confirmed_documents"]:
        page = f", p.{doc['page']}" if doc.get("page") else ""
        lines.append(f"• {doc['title']} ({doc['doc_type']}{page})")
    if row["evidence_count"] and not row["confirmed_documents"]:
        lines.append(f"• {row['evidence_count']} evidence item(s) on linked control")
    return "\n".join(lines) or "—"


async def _context(db: AsyncSession, org_id: UUID, framework_id: UUID, include_suggestions: bool) -> dict:
    framework = await assessment_service.require_selected(db, org_id, framework_id)
    rows = await assessment_service.build_assessment_rows(db, org_id, framework_id, include_suggestions)
    score = scoring_service.compute_score(framework, rows, include_suggestions)
    org = (await db.execute(select(Organization).where(Organization.id == org_id))).scalar_one()
    profile = await get_profile(db, org_id)
    return {"framework": framework, "rows": rows, "score": score, "org": org, "profile": profile,
            "kind": scoring_service.framework_kind(framework)}


def _score_headline(score: dict) -> str:
    if score["method"] == "sprs":
        return f"SPRS {score['sprs']['score']} / {score['sprs']['max_score']}"
    if score["method"] == "pass_fail":
        return "All practices met" if score["level1"]["all_met"] else "Not met"
    return f"{score['score_pct']}% ({score['rating']})"


def build_ssp_blocks(ctx: dict, include_suggestions: bool) -> list[dict]:
    fw, rows, score, org, profile = ctx["framework"], ctx["rows"], ctx["score"], ctx["org"], ctx["profile"]
    p = profile
    name = (p.system_name if p and p.system_name else org.name)
    today = datetime.now(timezone.utc).strftime("%B %d, %Y")

    blocks: list[dict] = [
        {"t": "title", "text": "System Security Plan",
         "subtitle": f"{fw.name} ({fw.version}) — {name}  |  Generated {today}"},
        {"t": "callout", "level": "warn",
         "text": "DRAFT for review. Statements marked “auto-drafted” were generated from imported documents and must be "
                 "verified and approved by the system owner before this plan is relied upon or submitted."},
    ]
    for caveat in score["caveats"]:
        blocks.append({"t": "callout", "level": "info", "text": caveat})

    blocks += [
        {"t": "h1", "text": "1. System Identification"},
        {"t": "kv", "rows": [
            ("System name", name), ("Abbreviation", p.system_abbreviation if p else None),
            ("Organization", org.name), ("Industry", org.industry),
            ("CAGE code", p.cage_code if p else None), ("UEI / DUNS", p.duns_uei if p else None),
            ("Operating status", status_label(p.operating_status) if p else None),
            ("Information types", p.data_types if p else None),
            ("Categorization", p.categorization if p else None),
            ("System description", p.system_description if p else None),
        ]},
        {"t": "h1", "text": "2. Roles and Responsibilities"},
        {"t": "kv", "rows": [
            ("System owner", p.system_owner if p else None),
            ("Security officer (ISSO/CISO)", p.security_officer if p else None),
            ("Authorizing / executive official", p.authorizing_official if p else None),
        ]},
    ]
    if p and p.roles:
        blocks.append({"t": "table", "headers": ["Role", "Name", "Responsibilities"],
                       "widths": [0.22, 0.22, 0.56],
                       "rows": [[r.get("role"), r.get("name"), r.get("responsibilities")] for r in p.roles]})

    blocks += [
        {"t": "h1", "text": "3. System Environment and Boundary"},
        {"t": "kv", "rows": [
            ("Authorization boundary", p.boundary_description if p else None),
            ("Operating environment", p.environment_description if p else None),
            ("Network architecture", p.network_architecture if p else None),
            ("Cloud providers", ", ".join(map(str, (org.cloud_providers or {}).keys())) if isinstance(org.cloud_providers, dict)
             else (", ".join(map(str, org.cloud_providers)) if org.cloud_providers else None)),
        ]},
        {"t": "h2", "text": "System interconnections"},
    ]
    if p and p.interconnections:
        blocks.append({"t": "table", "headers": ["System / Service", "Type", "Description"], "widths": [0.25, 0.2, 0.55],
                       "rows": [[i.get("name"), i.get("type"), i.get("description")] for i in p.interconnections]})
    else:
        blocks.append({"t": "p", "text": "No interconnections have been documented."})

    counts = score["counts"]
    blocks += [
        {"t": "h1", "text": "4. Assessment Summary"},
        {"t": "kv", "rows": [
            ("Framework", f"{fw.name} — {fw.version}"), ("Result", _score_headline(score)),
            ("Requirements", score["total_requirements"]),
            ("Met", counts["met"]), ("Partially met", counts["partially_met"]), ("Not met", counts["not_met"]),
            ("Not applicable", counts["not_applicable"]), ("Not yet assessed", counts["not_assessed"]),
        ]},
        {"t": "h1", "text": "5. Requirement Implementation"},
    ]

    current_domain = None
    domain_rows: list[list] = []

    def flush(domain: str | None) -> None:
        if domain is not None and domain_rows:
            blocks.append({"t": "table", "headers": ["Requirement", "Status", "Implementation statement", "Supporting evidence"],
                           "widths": [0.22, 0.10, 0.44, 0.24], "status_col": 1, "rows": list(domain_rows)})
        domain_rows.clear()

    for row in rows:
        if row["domain_code"] != current_domain:
            flush(current_domain)
            current_domain = row["domain_code"]
            blocks.append({"t": "h2", "text": f"{row['domain_code']} — {row['domain_name']}"})
        req_cell = f"{row['code']}\n{row['title']}"
        if row.get("point_value") and ctx["kind"] == "cmmc_l2":
            req_cell += f"\n({row['point_value']} pt)"
        responsible = f"\nOwner: {row['responsible_role']}" if row.get("responsible_role") else ""
        domain_rows.append([req_cell, status_label(row["effective_status"]),
                            _statement(row, include_suggestions) + responsible, _evidence_cell(row)])
    flush(current_domain)

    docs: dict[UUID, dict] = {}
    for row in rows:
        for d in row["confirmed_documents"]:
            docs.setdefault(d["document_id"], {**d, "reqs": []})["reqs"].append(row["code"])
    blocks += [{"t": "h1", "text": "Appendix A — Supporting Document Inventory"}]
    if docs:
        blocks.append({"t": "table", "headers": ["Document", "Type", "Addresses requirements"], "widths": [0.4, 0.12, 0.48],
                       "rows": [[d["title"], d["doc_type"], ", ".join(sorted(set(d["reqs"])))] for d in docs.values()]})
    else:
        blocks.append({"t": "p", "text": "No documents have been confirmed as evidence yet."})

    open_gaps = [r for r in rows if r["effective_status"] in ("not_met", "partially_met", "not_assessed")]
    blocks.append({"t": "h1", "text": "Appendix B — Open Items (see POA&M)"})
    if ctx["kind"] == "cmmc_l1":
        blocks.append({"t": "p", "text": "CMMC Level 1 does not allow a POA&M; all practices must be met. An internal tracking plan can be generated from the Results page."})
    if open_gaps:
        blocks.append({"t": "bullets", "items": [f"{r['code']} — {r['title']} ({status_label(r['effective_status'])})" for r in open_gaps]})
    else:
        blocks.append({"t": "p", "text": "No open items."})

    blocks += [
        {"t": "h1", "text": "Approval"},
        {"t": "kv", "rows": [("Prepared by", ""), ("System owner signature / date", ""), ("Security officer signature / date", "")]},
    ]
    return blocks


def build_poam_model(ctx: dict, items: list[dict]) -> dict:
    score, org, profile = ctx["score"], ctx["org"], ctx["profile"]
    return {
        "framework_name": ctx["framework"].name,
        "system_name": (profile.system_name if profile and profile.system_name else org.name),
        "org_name": org.name,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "sprs_score": score["sprs"]["score"] if score["method"] == "sprs" else None,
        "score_pct": score["score_pct"],
        "caveats": score["caveats"],
        "items": items,
        "sprs": score.get("sprs"),
        "kind": ctx["kind"],
    }


def build_poam_blocks(model: dict) -> list[dict]:
    open_items = [i for i in model["items"] if i["status"] in ("open", "in_progress")]
    blocks: list[dict] = [
        {"t": "title", "text": "Plan of Action & Milestones",
         "subtitle": f"{model['framework_name']} — {model['system_name']}  |  {model['generated_at'][:10]}"},
        {"t": "kv", "rows": [
            ("Organization", model["org_name"]), ("Open items", len(open_items)),
            ("Total items", len(model["items"])),
            ("SPRS score" if model["sprs_score"] is not None else "Compliance score",
             model["sprs_score"] if model["sprs_score"] is not None else f"{model['score_pct']}%"),
        ]},
    ]
    ineligible = [i for i in open_items if i.get("poam_eligible") is False]
    if model.get("kind") == "cmmc_l1":
        blocks.append({"t": "callout", "level": "warn",
                       "text": "CMMC Level 1 does not allow a POA&M: all 17 practices must be MET at assessment time. "
                               "This plan is for internal tracking only and does not change the Level 1 determination."})
    elif ineligible:
        blocks.append({"t": "callout", "level": "warn",
                       "text": f"{len(ineligible)} open item(s) are NOT eligible for a POA&M under the CMMC rules. They are "
                               "tracked here for planning, but cannot be relied on to secure a conditional status."})
    sprs = model.get("sprs")
    if sprs:
        level = {"conditional": "info", "final": "info"}.get(sprs["level2_tier"], "warn")
        blocks.append({"t": "callout", "level": level, "text": sprs["level2_status"]})
        if sprs["poam_blockers"]:
            blocks.append({"t": "callout", "level": "warn",
                           "text": f"{len(sprs['poam_blockers'])} unmet requirement(s) cannot be placed on a POA&M for a conditional "
                                   "Level 2 status and must be implemented. They are listed at the end of this document."})
    for caveat in model["caveats"]:
        blocks.append({"t": "callout", "level": "info", "text": caveat})

    rows = []
    for i in model["items"]:
        milestones = "\n".join(f"{'☑' if m.get('done') else '☐'} {m.get('description')} — {m.get('due_date')}" for m in i["milestones"])
        rows.append([i["item_number"], f"{i['requirement_code']}\n{i['requirement_title']}", i["weakness"],
                     i["point_value"] if i["point_value"] is not None else "—", i["responsible_party"] or "TBD",
                     i["scheduled_completion"], milestones, status_label(i["status"])])
    blocks.append({"t": "table", "headers": ["#", "Requirement", "Weakness", "Pts", "Responsible", "Due", "Milestones", "Status"],
                   "widths": [0.04, 0.16, 0.24, 0.05, 0.10, 0.09, 0.22, 0.10], "status_col": 7, "rows": rows})
    if sprs and sprs["poam_blockers"]:
        blocks.append({"t": "h1", "text": "Requirements not eligible for a POA&M"})
        blocks.append({"t": "table", "headers": ["Requirement", "Title", "Status", "Reason"], "widths": [0.17, 0.38, 0.15, 0.30],
                       "status_col": 2,
                       "rows": [[b["code"], b["title"], status_label(b["status"]), b["reason"]] for b in sprs["poam_blockers"]]})
    return blocks


def build_score_blocks(ctx: dict) -> list[dict]:
    fw, score, org = ctx["framework"], ctx["score"], ctx["org"]
    counts = score["counts"]
    blocks: list[dict] = [
        {"t": "title", "text": "Compliance Score Report",
         "subtitle": f"{fw.name} ({fw.version}) — {org.name}  |  {score['generated_at'][:10]}"},
        {"t": "kv", "rows": [
            ("Result", _score_headline(score)), ("Weighted compliance", f"{score['score_pct']}% — {score['rating']}"),
            ("Requirements", score["total_requirements"]),
            ("Assessed", f"{score['assessed_count']} ({score['assessed_pct']}%)"),
            ("Reviewer-confirmed statuses", score["human_assessed_count"]),
            ("Includes unconfirmed suggestions", "Yes" if score["include_suggestions"] else "No"),
        ]},
    ]
    for caveat in score["caveats"]:
        blocks.append({"t": "callout", "level": "warn", "text": caveat})

    blocks += [
        {"t": "h1", "text": "Status Breakdown"},
        {"t": "table", "headers": ["Status", "Requirements"], "widths": [0.5, 0.5], "status_col": 0,
         "rows": [[status_label(k), v] for k, v in counts.items()]},
        {"t": "h1", "text": "Score by Domain"},
        {"t": "table", "headers": ["Domain", "Total", "Met", "Partial", "Not met", "N/A", "Unassessed", "Score"],
         "widths": [0.32, 0.08, 0.08, 0.09, 0.09, 0.07, 0.13, 0.14],
         "rows": [[f"{d['code']} — {d['name']}", d["total"], d["met"], d["partially_met"], d["not_met"],
                   d["not_applicable"], d["not_assessed"], f"{d['score_pct']}%"] for d in score["domain_scores"]]},
    ]

    if score["method"] == "sprs":
        s = score["sprs"]
        blocks += [
            {"t": "h1", "text": "SPRS Score (DoD Assessment Methodology)"},
            {"t": "kv", "rows": [("SPRS score", f"{s['score']} (range {s['min_score']} to {s['max_score']})"),
                                  ("Total points deducted", s["total_deducted"]),
                                  ("System Security Plan in place", "Yes" if s["ssp_in_place"] else "No"),
                                  ("Level 2 status", s["level2_status"])]},
        ]
        if s["note"]:
            blocks.append({"t": "callout", "level": "warn", "text": s["note"]})
        if s["deductions"]:
            blocks.append({"t": "table", "headers": ["Requirement", "Title", "Status", "Points", "Deduction"],
                           "widths": [0.17, 0.4, 0.15, 0.12, 0.16], "status_col": 2,
                           "rows": [[d["code"], d["title"], status_label(d["status"]), d["point_value"], f"-{d['deduction']}"]
                                    for d in s["deductions"]]})
    elif score["method"] == "pass_fail":
        l1 = score["level1"]
        blocks += [{"t": "h1", "text": "Level 1 Determination"}, {"t": "callout", "level": "info" if l1["all_met"] else "warn", "text": l1["status"]}]
        if l1["unmet"]:
            blocks.append({"t": "table", "headers": ["Practice", "Title", "Status"], "widths": [0.2, 0.55, 0.25], "status_col": 2,
                           "rows": [[u["code"], u["title"], status_label(u["status"])] for u in l1["unmet"]]})

    blocks.append({"t": "h1", "text": "Open Gaps (highest impact first)"})
    if score["gaps"]:
        blocks.append({"t": "table", "headers": ["Requirement", "Title", "Status", "Weight", "Evidence"],
                       "widths": [0.17, 0.43, 0.14, 0.12, 0.14], "status_col": 2,
                       "rows": [[g["code"], g["title"], status_label(g["status"]),
                                 (f"-{g['deduction']}" if g["deduction"] else (g["point_value"] or "—")), g["evidence_count"]]
                                for g in score["gaps"][:120]]})
    else:
        blocks.append({"t": "p", "text": "No open gaps."})

    blocks += [
        {"t": "h1", "text": "Methodology"},
        {"t": "bullets", "items": [
            "Each requirement is assessed as Met, Partially met, Not met or Not applicable. Unassessed requirements are scored as Not met.",
            "Weighted compliance: Met = 100%, Partially met = 50%, Not met = 0%; weighted by point value where the framework defines one.",
            "CMMC Level 2 uses the DoD Assessment Methodology: start at 110 and deduct each unimplemented requirement's point value (1, 3 or 5).",
            "Evidence is mapped from imported documents. Mappings are suggestions until a reviewer confirms them.",
        ]},
    ]
    return blocks


def _score_csv(score: dict) -> tuple[list[str], list[list]]:
    return (["Requirement", "Title", "Domain", "Status", "Point value", "Deduction", "Evidence items"],
            [[g["code"], g["title"], g["domain"], g["status"], g["point_value"], g["deduction"], g["evidence_count"]]
             for g in score["gaps"]])


# --------------------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------------------

async def generate(
    db: AsyncSession, org_id: UUID, user: User, kind: str, framework_id: UUID, fmt: str,
    include_suggestions: bool = False, include_unassessed: bool = False,
) -> Report:
    if kind not in KINDS:
        raise BadRequestError(f"kind must be one of {', '.join(KINDS)}")
    if fmt not in KINDS[kind]["formats"]:
        raise BadRequestError(f"{KINDS[kind]['label']} can be exported as: {', '.join(KINDS[kind]['formats'])}")

    ctx = await _context(db, org_id, framework_id, include_suggestions)
    framework, score = ctx["framework"], ctx["score"]
    title = f"{KINDS[kind]['label']} — {framework.name}"

    if kind == "score_report" and score["assessed_count"] == 0 and not include_suggestions:
        raise ConflictError("Nothing has been assessed yet. Assess requirements (or include suggestions) first.")

    if kind == "poam":
        items = await poam_service.sync_poam(db, org_id, framework_id, include_suggestions, include_unassessed)
        if not [i for i in items if i["status"] in ("open", "in_progress")]:
            raise ConflictError("There are no open gaps, so no POA&M is needed for this framework.")
        model = build_poam_model(ctx, items)
        if fmt == "xlsx":
            data = await asyncio.to_thread(exporters.render_poam_xlsx, model)
        elif fmt == "csv":
            data = exporters.render_csv(
                ["POA&M Item", "Requirement", "Title", "Weakness", "Point value", "Responsible", "Resources",
                 "Scheduled completion", "Milestones", "Status", "Eligible for POA&M", "Comments"],
                [[i["item_number"], i["requirement_code"], i["requirement_title"], i["weakness"], i["point_value"],
                  i["responsible_party"], i["resources_required"], i["scheduled_completion"],
                  "; ".join(f"{m.get('description')} ({m.get('due_date')})" for m in i["milestones"]),
                  i["status"], i["poam_eligible"], i["comments"]] for i in items])
        elif fmt == "json":
            data = exporters.render_json(model)
        else:
            blocks = build_poam_blocks(model)
            data = await asyncio.to_thread(exporters.render_docx if fmt == "docx" else exporters.render_pdf, blocks)
    elif kind == "ssp":
        if fmt == "json":
            data = exporters.render_json({"framework": framework.name, "score": score, "requirements": ctx["rows"]})
        else:
            blocks = build_ssp_blocks(ctx, include_suggestions)
            data = await asyncio.to_thread(exporters.render_docx if fmt == "docx" else exporters.render_pdf, blocks)
    else:
        if fmt == "json":
            data = exporters.render_json(score)
        elif fmt == "csv":
            headers, rows = _score_csv(score)
            data = exporters.render_csv(headers, rows)
        else:
            blocks = build_score_blocks(ctx)
            data = await asyncio.to_thread(exporters.render_docx if fmt == "docx" else exporters.render_pdf, blocks)

    report_id = uuid4()
    filename = f"{_slug(kind)}-{_slug(framework.name)}-{datetime.now(timezone.utc):%Y%m%d}.{fmt}"
    key = filestore.build_key(org_id, "deliverables", report_id, filename)
    await asyncio.to_thread(filestore.save_bytes, key, data)

    report = Report(
        id=report_id, org_id=org_id, title=title, report_type=kind, format=fmt, status="completed",
        parameters={
            "framework_id": str(framework_id), "framework_name": framework.name, "filename": filename,
            "size_bytes": len(data), "include_suggestions": include_suggestions,
            "headline": _score_headline(score), "score_pct": score["score_pct"],
            "sprs": score["sprs"]["score"] if score["method"] == "sprs" else None,
        },
        generated_at=datetime.now(timezone.utc), file_url=f"fs://{key}", requested_by_id=user.id,
    )
    db.add(report)
    await db.commit()
    await db.refresh(report)
    return report


async def list_deliverables(db: AsyncSession, org_id: UUID, kind: str | None = None, page: int = 1, page_size: int = 50):
    from sqlalchemy import func

    conditions = [Report.org_id == org_id, Report.report_type.in_(list(KINDS))]
    if kind:
        conditions.append(Report.report_type == kind)
    total = (await db.execute(select(func.count()).select_from(Report).where(*conditions))).scalar() or 0
    rows = await db.execute(
        select(Report).where(*conditions).order_by(Report.created_at.desc())
        .offset((page - 1) * page_size).limit(page_size)
    )
    return list(rows.scalars().all()), total


async def read_deliverable(db: AsyncSession, org_id: UUID, report_id: UUID) -> tuple[bytes, str, str]:
    report = (
        await db.execute(select(Report).where(Report.id == report_id, Report.org_id == org_id))
    ).scalar_one_or_none()
    if not report or not report.file_url or not report.file_url.startswith("fs://"):
        raise NotFoundError("Deliverable not found")
    key = report.file_url[5:]
    if not filestore.key_belongs_to_org(key, org_id) or not filestore.exists(key):
        raise NotFoundError("The deliverable file is no longer available")
    data = await asyncio.to_thread(filestore.read_bytes, key)
    filename = (report.parameters or {}).get("filename") or f"{report.report_type}.{report.format}"
    return data, filename, MEDIA_TYPES.get(report.format, "application/octet-stream")


async def delete_deliverable(db: AsyncSession, org_id: UUID, report_id: UUID) -> None:
    report = (
        await db.execute(select(Report).where(Report.id == report_id, Report.org_id == org_id))
    ).scalar_one_or_none()
    if not report:
        raise NotFoundError("Deliverable not found")
    if report.file_url and report.file_url.startswith("fs://") and filestore.key_belongs_to_org(report.file_url[5:], org_id):
        await asyncio.to_thread(filestore.delete, report.file_url[5:])
    await db.delete(report)
    await db.commit()
