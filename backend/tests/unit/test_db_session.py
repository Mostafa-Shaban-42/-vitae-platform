import uuid
from unittest.mock import AsyncMock

import pytest

from app.db.session import apply_rls_context


@pytest.mark.parametrize(("bypass_rls", "expected"), [(True, "on"), (False, "off")])
@pytest.mark.asyncio
async def test_apply_rls_context_uses_postgres_policy_values(bypass_rls: bool, expected: str) -> None:
    session = AsyncMock()
    organization_id = uuid.uuid4()

    await apply_rls_context(session, org_id=organization_id, bypass_rls=bypass_rls)

    bypass_call = session.execute.await_args_list[0]
    tenant_call = session.execute.await_args_list[1]
    assert bypass_call.args[1] == {"bypass": expected}
    assert tenant_call.args[1] == {"org_id": str(organization_id)}