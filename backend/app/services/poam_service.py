"""Plan of Action & Milestones (POA&M) management."""

from __future__ import annotations

from datetime import date, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models.assessment import PoamItem
from app.services import assessment_service, scoring_service

OPEN_STATUSES = ("open", "in_progress")


def _default_milestones(start: date, end: date) -> list[dict]:
    span = max((end - start).days, 30)
    return [
        {"description": "Assign an owner and approve the remediation plan", "due_date": (start + timedelta(days=min(14, span // 6))).isoformat(), "done": False},
        {"description": "Implement the requirement and update policies/procedures", "due_date": (start + timedelta(days=span * 2 // 3)).isoformat(), "done": False},
        {"description": "Collect evidence and verify the requirement is fully met", "due_date": end.isoformat(), "done": False},
    ]


def _weakness_text(row: dict) -> str:
    status = "partially implemented" if row["effective_status"] == "partially_met" else (
        "not implemented" if row["effective_status"] == "not_met" else "not yet assessed"
    )
    text = f"{row['code']} ({row['title']}) is {status}."
    if row.get("notes"):
        text += f" Assessor notes: {row['notes']}"
    elif not (row["confirmed_documents"] or row["evidence_count"]):
        text += " No supporting policy, procedure or evidence has been mapped to this requirement."
    return text


async def ensure_applicable(db: AsyncSession, org_id: UUID, framework_id: UUID):
    """A POA&M can be built for any selected framework.

    Eligibility under the CMMC rules is reported per item (``poam_eligible``) rather than enforced:
    ineligible items are still tracked, and every export says they cannot be relied on to secure a
    conditional Level 2 status (and that Level 1 allows no POA&M at all).
    """
    return await assessment_service.require_selected(db, org_id, framework_id)


async def sync_poam(
    db: AsyncSession, org_id: UUID, framework_id: UUID, include_suggestions: bool = False,
    include_unassessed: bool = False,
) -> list[dict]:
    """Create/refresh POA&M items for every requirement that is not fully met.

    Items you have edited are never overwritten. Items whose requirement is now met are closed.
    """
    framework = await ensure_applicable(db, org_id, framework_id)
    kind = scoring_service.framework_kind(framework)
    rows = await assessment_service.build_assessment_rows(db, org_id, framework_id, include_suggestions)
    row_by_req = {r["requirement_id"]: r for r in rows}

    wanted = {"not_met", "partially_met"} | ({"not_assessed"} if include_unassessed else set())
    items = {
        i.requirement_id: i
        for i in (await db.execute(
            select(PoamItem).where(PoamItem.org_id == org_id, PoamItem.framework_id == framework_id)
        )).scalars().all()
    }

    today = date.today()
    horizon = today + timedelta(days=180 if kind == "cmmc_l2" else 90)

    for row in rows:
        item = items.get(row["requirement_id"])
        if row["effective_status"] in wanted:
            if item is None:
                db.add(PoamItem(
                    org_id=org_id, framework_id=framework_id, requirement_id=row["requirement_id"],
                    weakness=_weakness_text(row), point_value=row["point_value"],
                    responsible_party=row["responsible_role"], scheduled_completion=horizon,
                    milestones=_default_milestones(today, horizon), status="open",
                    identified_by="MachGRC self-assessment", auto_generated=True,
                ))
            elif item.status == "closed" and item.auto_generated:
                item.status = "open"
                item.weakness = _weakness_text(row)
        elif item is not None and item.status in OPEN_STATUSES and item.auto_generated:
            item.status = "closed"
            item.comments = ((item.comments or "") + " Requirement now assessed as met.").strip()
    await db.flush()

    all_items = list((await db.execute(
        select(PoamItem).where(PoamItem.org_id == org_id, PoamItem.framework_id == framework_id)
    )).scalars().all())
    all_items.sort(key=lambda i: (row_by_req[i.requirement_id]["domain_code"] if i.requirement_id in row_by_req else "",
                                  row_by_req[i.requirement_id]["code"] if i.requirement_id in row_by_req else ""))
    for number, item in enumerate(all_items, start=1):
        item.item_number = number
    await db.commit()

    return [serialize_item(i, row_by_req.get(i.requirement_id), kind) for i in all_items if i.requirement_id in row_by_req]


def serialize_item(item: PoamItem, row: dict | None, kind: str) -> dict:
    if kind == "cmmc_l1":
        eligible = False  # Level 1 allows no POA&M: every practice must be met
    elif row and kind == "cmmc_l2":
        eligible = scoring_service.poam_eligible(row)
    else:
        eligible = None
    return {
        "id": item.id,
        "item_number": item.item_number,
        "requirement_id": item.requirement_id,
        "requirement_code": row["code"] if row else None,
        "requirement_title": row["title"] if row else None,
        "domain": row["domain_name"] if row else None,
        "requirement_status": row["effective_status"] if row else None,
        "weakness": item.weakness,
        "point_value": item.point_value,
        "responsible_party": item.responsible_party,
        "resources_required": item.resources_required,
        "scheduled_completion": item.scheduled_completion,
        "milestones": item.milestones or [],
        "status": item.status,
        "comments": item.comments,
        "identified_by": item.identified_by,
        "poam_eligible": eligible,
    }


async def update_item(db: AsyncSession, org_id: UUID, item_id: UUID, data: dict) -> PoamItem:
    item = (
        await db.execute(select(PoamItem).where(PoamItem.id == item_id, PoamItem.org_id == org_id))
    ).scalar_one_or_none()
    if not item:
        raise NotFoundError(f"POA&M item {item_id} not found")
    for key in ("weakness", "responsible_party", "resources_required", "scheduled_completion",
                "milestones", "status", "comments"):
        if key in data and data[key] is not None:
            setattr(item, key, data[key])
    item.auto_generated = False  # a person has taken ownership of this entry
    await db.commit()
    await db.refresh(item)
    return item
