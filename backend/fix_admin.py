import asyncio
import os
from sqlalchemy import select
from app.core.permissions import sync_rbac
from app.core.security import hash_password
from app.db.enums import RoleName
from app.db.models import Organization, Role, User, UserRole
from app.db.session import get_uow

async def main():
    email = "admin@vita.com"
    password = "super_admin123456789#"
    async with get_uow(bypass_rls=True) as s:
        await sync_rbac(s)
    async with get_uow(bypass_rls=True) as s:
        existing = (await s.execute(select(User).where(User.email == email))).scalar_one_or_none()
        if existing:
            print(f"User {email} already exists, will just fix role")
            user = existing
            org_id = user.organization_id
        else:
            org = (await s.execute(select(Organization).where(Organization.slug == "vita-egypt"))).scalar_one_or_none()
            if not org:
                print("No org vita-egypt found, creating one")
                org = Organization(name="VITA Medical Center", legal_name="VITA Healthcare", slug="vita-egypt")
                s.add(org)
                await s.flush()
            print(f"Using org {org.slug} {org.id}")
            user = User(organization_id=org.id, email=email, password_hash=hash_password(password), full_name="VITA Platform Administrator", is_active=True)
            s.add(user)
            await s.flush()
            org_id = org.id
            print(f"Created user {email}")

        super_role = (await s.execute(select(Role).where(Role.organization_id.is_(None), Role.name == RoleName.SUPER_ADMIN.value))).scalar_one()
        has_role = (await s.execute(select(UserRole).where(UserRole.user_id == user.id, UserRole.role_id == super_role.id))).scalar_one_or_none()
        if not has_role:
            s.add(UserRole(user_id=user.id, role_id=super_role.id, organization_id=org_id))
            print("Assigned SUPER_ADMIN role")
        else:
            print("Already has SUPER_ADMIN role")
        print(f"DONE: {email} is SUPER_ADMIN")

asyncio.run(main())