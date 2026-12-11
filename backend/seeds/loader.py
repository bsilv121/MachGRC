"""Shared framework loader used by seed modules that carry scoring metadata."""

from sqlalchemy import select


async def load_framework(db, data: dict):
    from app.models.control_objective import ControlObjective
    from app.models.framework import Framework
    from app.models.framework_domain import FrameworkDomain
    from app.models.framework_requirement import FrameworkRequirement

    existing = (
        await db.execute(select(Framework).where(Framework.name == data["name"]))
    ).scalar_one_or_none()
    if existing:
        print(f"{data['name']} already seeded, skipping.")
        return existing

    framework = Framework(
        name=data["name"],
        version=data["version"],
        category=data.get("category"),
        description=data.get("description"),
    )
    db.add(framework)
    await db.flush()

    requirement_count = 0
    for domain_data in data["domains"]:
        domain = FrameworkDomain(
            framework_id=framework.id,
            code=domain_data["code"],
            name=domain_data["name"],
            description=domain_data.get("description"),
            sort_order=domain_data.get("sort_order", 0),
        )
        db.add(domain)
        await db.flush()

        for req_data in domain_data["requirements"]:
            req = FrameworkRequirement(
                domain_id=domain.id,
                code=req_data["code"],
                title=req_data["title"],
                description=req_data.get("description"),
                sort_order=req_data.get("sort_order", 0),
                point_value=req_data.get("point_value"),
                meta=req_data.get("meta") or {},
            )
            db.add(req)
            await db.flush()
            requirement_count += 1

            for obj in req_data.get("objectives", []):
                db.add(ControlObjective(
                    requirement_id=req.id,
                    code=obj["code"],
                    title=obj["title"],
                    sort_order=obj.get("sort_order", 0),
                ))

    await db.commit()
    print(f"Seeded {data['name']}: {len(data['domains'])} domains, {requirement_count} requirements.")
    return framework
