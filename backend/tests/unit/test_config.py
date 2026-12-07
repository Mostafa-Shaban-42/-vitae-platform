from uuid import UUID

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_production_settings_reject_development_defaults() -> None:
    with pytest.raises(ValidationError):
        Settings(environment="production")


def test_production_settings_accept_complete_secure_configuration() -> None:
    settings = Settings(
        environment="production",
        database_url="postgresql+asyncpg://vitae_app:" + "d" * 64 + "@postgres:5432/vitae",
        redis_url="redis://:" + "r" * 64 + "@redis:6379/0",
        jwt_secret="j" * 64,
        field_encryption_key="e" * 64,
        cors_allowed_origins="https://clinic.example,https://portal.example",
        public_organization_id=UUID("00000000-0000-0000-0000-000000000001"),
    )

    assert settings.cors_origins == ["https://clinic.example", "https://portal.example"]