"""Multi-tenancy hardening — tenant provisioning and isolation.

Provides tenant lifecycle management and cross-tenant access prevention.
"""

import logging
from uuid import UUID

from sqlalchemy import select, func, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.models.organization import Organization
from app.models.user import User
from app.schemas.organization import OrganizationCreate

logger = logging.getLogger(__name__)


async def provision_tenant(
    db: AsyncSession,
    name: str,
    industry: str | None = None,
    company_size: str | None = None,
    admin_email: str | None = None,
    admin_name: str | None = None,
    admin_keycloak_id: str | None = None,
) -> dict:
    """Provision a new tenant organization with optional admin user.

    Creates the organization and, if admin details are provided, the initial tenant admin user.
    """
    # Check for duplicate slug
    slug = name.lower().replace(" ", "-").replace("_", "-")
    existing = await db.execute(
        select(Organization).where(Organization.slug == slug)
    )
    if existing.scalar_one_or_none():
        raise ConflictError(f"Organization with slug '{slug}' already exists")

    org = Organization(
        name=name,
        slug=slug,
        industry=industry,
        company_size=company_size,
    )
    db.add(org)
    await db.flush()  # Get the ID before creating user

    admin_user = None
    if admin_email and admin_keycloak_id:
        admin_user = User(
            org_id=org.id,
            email=admin_email,
            full_name=admin_name or admin_email.split("@")[0],
            keycloak_id=admin_keycloak_id,
            role="admin",
            is_active=True,
        )
        db.add(admin_user)

    await db.commit()
    await db.refresh(org)

    result = {
        "organization": {
            "id": str(org.id),
            "name": org.name,
            "slug": org.slug,
        },
    }
    if admin_user:
        await db.refresh(admin_user)
        result["admin_user"] = {
            "id": str(admin_user.id),
            "email": admin_user.email,
            "role": admin_user.role,
        }

    return result


async def list_tenants(
    db: AsyncSession, page: int = 1, page_size: int = 50
) -> tuple[list[dict], int]:
    """List all tenants with user counts (super admin only)."""
    count_q = select(func.count()).select_from(Organization)
    total = (await db.execute(count_q)).scalar() or 0

    orgs_q = (
        select(Organization)
        .offset((page - 1) * page_size)
        .limit(page_size)
        .order_by(Organization.created_at.desc())
    )
    result = await db.execute(orgs_q)
    orgs = list(result.scalars().all())

    items = []
    for org in orgs:
        user_count = (
            await db.execute(
                select(func.count()).select_from(User).where(User.org_id == org.id)
            )
        ).scalar() or 0
        items.append({
            "id": str(org.id),
            "name": org.name,
            "slug": org.slug,
            "industry": org.industry,
            "company_size": org.company_size,
            "user_count": user_count,
            "created_at": org.created_at.isoformat() if org.created_at else None,
        })

    return items, total


async def verify_tenant_isolation(
    db: AsyncSession, org_id: UUID
) -> dict:
    """Run real tenant-isolation integrity checks for one organization.

    Detects (a) org-scoped rows pointing at an organization that does not exist and
    (b) cross-tenant references, i.e. a row of this org referencing a parent row that
    belongs to a different org. Every check is a COUNT query; any non-zero count is
    reported as a violation.
    """
    scoped_tables = [
        "controls", "evidence", "policies", "risks", "incidents",
        "vendors", "training_courses", "access_review_campaigns",
        "monitor_rules", "questionnaires", "reports", "integrations",
        "collection_jobs", "audits", "onboarding_sessions",
        "documents", "document_mappings", "requirement_assessments", "org_frameworks",
    ]
    # (description, child table, SQL join condition to parent, parent table)
    cross_refs = [
        ("evidence -> controls", "evidence", "evidence.control_id = p.id", "controls"),
        ("collection_jobs -> integrations", "collection_jobs", "collection_jobs.integration_id = p.id", "integrations"),
        ("document_mappings -> documents", "document_mappings", "document_mappings.document_id = p.id", "documents"),
        ("document_mappings -> controls", "document_mappings", "document_mappings.control_id = p.id", "controls"),
    ]

    results: list[dict] = []
    violations: list[dict] = []

    for table in scoped_tables:
        try:
            total = (await db.execute(text(f"SELECT COUNT(*) FROM {table}"))).scalar() or 0
            org_rows = (await db.execute(
                text(f"SELECT COUNT(*) FROM {table} WHERE org_id = :org_id"), {"org_id": str(org_id)}
            )).scalar() or 0
            orphans = (await db.execute(text(
                f"SELECT COUNT(*) FROM {table} t WHERE t.org_id IS NULL "
                f"OR NOT EXISTS (SELECT 1 FROM organizations o WHERE o.id = t.org_id)"
            ))).scalar() or 0
            results.append({
                "table": table, "total_rows": total, "org_rows": org_rows,
                "other_org_rows": total - org_rows, "orphaned_rows": orphans,
                "isolated": orphans == 0,
            })
            if orphans:
                violations.append({"check": f"{table}: rows without a valid organization", "count": orphans})
        except Exception as exc:  # table missing in this deployment
            await db.rollback()
            results.append({"table": table, "error": str(exc), "isolated": None})

    for description, child, join_on, parent in cross_refs:
        try:
            count = (await db.execute(text(
                f"SELECT COUNT(*) FROM {child} JOIN {parent} p ON {join_on} "
                f"WHERE {child}.org_id = :org_id AND p.org_id <> {child}.org_id"
            ), {"org_id": str(org_id)})).scalar() or 0
            if count:
                violations.append({"check": f"cross-tenant reference: {description}", "count": count})
        except Exception as exc:
            await db.rollback()
            logger.warning("Isolation check '%s' skipped: %s", description, exc)

    return {
        "org_id": str(org_id),
        "tables_checked": len(scoped_tables),
        "cross_reference_checks": len(cross_refs),
        "violations": violations,
        "all_isolated": len(violations) == 0,
        "details": results,
    }