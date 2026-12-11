"""First-run bootstrap: create an organization and link Keycloak identities to MachGRC users.

MachGRC authorizes from its own `users` table, so every Keycloak identity needs a row here.

Usage:
    python -m seeds.bootstrap                      # demo org + the two users in the sample Keycloak realm
    python -m seeds.bootstrap --org "Acme Defense" --email me@acme.com --name "Me" \
        --keycloak-id <sub from Keycloak> --role super_admin
"""
import argparse
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app.models  # noqa: F401,E402

DEMO_USERS = [
    # keycloak ids match infra/keycloak/realm-export.json
    ("00000000-0000-4000-8000-000000000001", "admin@machgrc.local", "Platform Admin", "super_admin"),
    ("00000000-0000-4000-8000-000000000002", "manager@machgrc.local", "Compliance Manager", "compliance_manager"),
]


def _slug(name: str) -> str:
    return "".join(c if c.isalnum() else "-" for c in name.lower()).strip("-")


async def main(args) -> None:
    from sqlalchemy import select

    from app.core.database import Base, async_session, engine
    from app.models.organization import Organization
    from app.models.user import User

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    users = (
        [(args.keycloak_id, args.email, args.name or args.email.split("@")[0], args.role)]
        if args.email and args.keycloak_id
        else DEMO_USERS
    )

    async with async_session() as db:
        slug = _slug(args.org)
        org = (await db.execute(select(Organization).where(Organization.slug == slug))).scalar_one_or_none()
        if org is None:
            org = Organization(name=args.org, slug=slug)
            db.add(org)
            await db.flush()
            print(f"Created organization '{org.name}' ({org.id})")
        else:
            print(f"Organization '{org.name}' already exists ({org.id})")

        for keycloak_id, email, name, role in users:
            exists = (await db.execute(select(User).where(User.keycloak_id == keycloak_id))).scalar_one_or_none()
            if exists:
                print(f"  user {email}: already linked")
                continue
            db.add(User(org_id=org.id, keycloak_id=keycloak_id, email=email, full_name=name, role=role))
            print(f"  user {email}: linked as {role}")
        await db.commit()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--org", default="MachGRC Demo Org")
    parser.add_argument("--email")
    parser.add_argument("--name")
    parser.add_argument("--keycloak-id")
    parser.add_argument("--role", default="admin")
    asyncio.run(main(parser.parse_args()))
