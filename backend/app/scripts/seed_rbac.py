# backend/app/scripts/seed_rbac.py
"""Idempotent RBAC permission and role matrix seeding CLI."""
import asyncio
from app.core.permissions import sync_rbac
from app.db.session import get_uow


async def main() -> None:
    async with get_uow(bypass_rls=True) as session:
        await sync_rbac(session)
    print("✅ RBAC permissions and system roles synchronized.")


if __name__ == "__main__":
    asyncio.run(main())