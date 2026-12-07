# backend/app/scripts/create_superadmin.py
"""Creates a platform SUPER_ADMIN user and initial demo organization for local development."""
import asyncio
import os
from sqlalchemy import select

from app.core.permissions import sync_rbac
from app.core.security import hash_password
from app.db.enums import RoleName
from app.db.models import Branch, Organization, Role, Specialty, User, UserRole
from app.db.session import get_uow


async def main() -> None:
    email = os.getenv("VITAE_ADMIN_EMAIL", "").strip().lower()
    password = os.getenv("VITAE_ADMIN_PASSWORD", "")
    if not email or len(password) < 16 or "replace-with" in password.lower():
        raise SystemExit("Set VITAE_ADMIN_EMAIL and a unique VITAE_ADMIN_PASSWORD (16+ characters) first.")

    async with get_uow(bypass_rls=True) as session:
        await sync_rbac(session)

    async with get_uow(bypass_rls=True) as session:

        existing = (await session.execute(select(User).where(User.email == email))).scalar_one_or_none()
        if existing is not None:
            print(f"ℹ️ Superadmin {email} already exists.")
            return

        org = Organization(
            name="VITA Medical Center",
            legal_name="VITA Healthcare",
            slug="vita-egypt",
        )
        session.add(org)
        await session.flush()

        branch = Branch(
            organization_id=org.id,
            code="CAI-01",
            name="Zamalek Flagship Clinic",
            city="Cairo",
        )
        specialty = Specialty(
            organization_id=org.id,
            code="CARDIO",
            name_en="Cardiology",
            name_ar="طب القلب والأوعية الدموية",
        )
        session.add_all([branch, specialty])

        user = User(
            organization_id=org.id,
            email=email,
            password_hash=hash_password(password),
            full_name="VITA Platform Administrator",
            is_active=True,
        )
        session.add(user)
        await session.flush()

        super_role = (
            await session.execute(
                select(Role).where(Role.organization_id.is_(None), Role.name == RoleName.SUPER_ADMIN.value)
            )
        ).scalar_one()

        session.add(
            UserRole(
                user_id=user.id,
                role_id=super_role.id,
                organization_id=org.id,
            )
        )
        print(f"Created SUPER_ADMIN ({email}) and demo organization ({org.slug}, {org.id}).")


if __name__ == "__main__":
    asyncio.run(main())