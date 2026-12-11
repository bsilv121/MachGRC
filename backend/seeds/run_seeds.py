"""Seed runner — loads the preloaded frameworks and template libraries.

Frameworks: SOC 2 Type II, ISO/IEC 27001:2022, HIPAA Security Rule, PCI DSS v4.0,
CMMC 2.0 Level 1 and CMMC 2.0 Level 2 (NIST SP 800-171 Rev. 2).
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Import all models at module level so Base.metadata knows about them
import app.models  # noqa: F401


async def main():
    from app.core.database import async_session, engine, Base

    # Create tables if they don't exist (dev convenience; production uses Alembic)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with async_session() as db:
        print("=" * 50)
        print("MachGRC Seed Runner")
        print("=" * 50)

        print("\n[1/10] SOC 2 Type II...")
        from seeds.soc2_framework import seed_soc2_framework
        from sqlalchemy import select
        from app.models.framework import Framework
        framework = await seed_soc2_framework(db)
        if framework is None:
            framework = (
                await db.execute(select(Framework).where(Framework.name == "SOC 2 Type II"))
            ).scalar_one_or_none()

        print("\n[2/10] ISO/IEC 27001...")
        from seeds.iso27001_framework import seed_iso27001_framework
        await seed_iso27001_framework(db)

        print("\n[3/10] HIPAA Security Rule...")
        from seeds.hipaa_framework import seed_hipaa_framework
        await seed_hipaa_framework(db)

        print("\n[4/10] PCI DSS v4.0...")
        from seeds.pci_dss_framework import seed_pci_dss_framework
        await seed_pci_dss_framework(db)

        print("\n[5/10] CMMC 2.0 Level 1 and Level 2...")
        from seeds.cmmc_framework import seed_cmmc_frameworks
        await seed_cmmc_frameworks(db)

        print("\n[6/10] Control templates...")
        from seeds.control_templates import seed_control_templates
        await seed_control_templates(db, framework)

        print("\n[7/10] Extended control templates...")
        from seeds.extended_control_templates import seed_extended_control_templates
        await seed_extended_control_templates(db)

        print("\n[8/10] Evidence templates...")
        from seeds.evidence_templates import seed_evidence_templates
        await seed_evidence_templates(db)

        print("\n[9/10] Extended evidence templates...")
        from seeds.extended_evidence_templates import seed_extended_evidence_templates
        await seed_extended_evidence_templates(db)

        print("\n[10/10] Policy templates...")
        from seeds.policy_templates import seed_policy_templates
        await seed_policy_templates(db)

        print("\n" + "=" * 50)
        print("Seeding complete!")
        print("=" * 50)


if __name__ == "__main__":
    asyncio.run(main())
