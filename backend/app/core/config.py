from functools import lru_cache
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import Field, PostgresDsn, RedisDsn, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="VITAE_", extra="ignore")

    environment: str = "development"
    database_url: PostgresDsn = Field(
        default="postgresql+asyncpg://vitae:vitae@localhost:5432/vitae"  # type: ignore[assignment]
    )
    redis_url: RedisDsn = Field(default="redis://localhost:6379/0")  # type: ignore[assignment]
    jwt_secret: SecretStr = SecretStr("change-me-in-env")
    jwt_access_ttl_seconds: int = 900
    jwt_refresh_ttl_seconds: int = 60 * 60 * 24 * 14
    field_encryption_key: SecretStr = SecretStr("change-me-in-env")
    cors_allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    public_organization_id: UUID | None = None
    resend_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    ai_model: str = "gemini-2.5-flash"
    default_timezone: str = "Africa/Cairo"
    appointment_hold_minutes: int = 15
    waitlist_offer_minutes: int = 30

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_allowed_origins.split(",") if origin.strip()]

    @model_validator(mode="after")
    def require_production_secrets_and_origins(self):
        if self.environment.lower() != "production":
            return self

        secrets = {
            "VITAE_JWT_SECRET": self.jwt_secret.get_secret_value(),
            "VITAE_FIELD_ENCRYPTION_KEY": self.field_encryption_key.get_secret_value(),
        }
        invalid_secrets = [
            name for name, value in secrets.items()
            if len(value) < 32 or "change-me" in value.lower() or "replace-with" in value.lower()
        ]
        if invalid_secrets:
            raise ValueError(f"Production requires strong, unique values for: {', '.join(invalid_secrets)}")
        if secrets["VITAE_JWT_SECRET"] == secrets["VITAE_FIELD_ENCRYPTION_KEY"]:
            raise ValueError("Production JWT and field-encryption keys must be different.")

        connection_passwords = {
            "VITAE_DATABASE_URL": urlsplit(str(self.database_url)).password,
            "VITAE_REDIS_URL": urlsplit(str(self.redis_url)).password,
        }
        invalid_connection_passwords = [
            name for name, value in connection_passwords.items()
            if value is None or len(value) < 32 or "replace-with" in value.lower()
        ]
        if invalid_connection_passwords:
            raise ValueError(f"Production requires unique credentials for: {', '.join(invalid_connection_passwords)}")

        if not self.cors_origins or any(
            urlsplit(origin).scheme != "https" or not urlsplit(origin).netloc or urlsplit(origin).path
            for origin in self.cors_origins
        ):
            raise ValueError("Production VITAE_CORS_ALLOWED_ORIGINS must contain only HTTPS origins.")
        if self.public_organization_id is None:
            raise ValueError("Production requires VITAE_PUBLIC_ORGANIZATION_ID for the public clinic directory.")
        database_host = urlsplit(str(self.database_url)).hostname
        redis_host = urlsplit(str(self.redis_url)).hostname
        if database_host in {"localhost", "127.0.0.1"} or redis_host in {"localhost", "127.0.0.1"}:
            raise ValueError("Production database and Redis URLs must not use localhost.")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
