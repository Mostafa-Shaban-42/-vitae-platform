"""Argon2id password hashing, JWT access/refresh tokens, and AES-256-GCM field encryption."""
import base64
from datetime import UTC, datetime, timedelta
import hashlib
import hmac
import os
import secrets
from typing import Any
import uuid

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import jwt

from app.core.config import get_settings
from app.core.errors import AuthenticationError

_ph = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4)
_JWT_ALG = "HS256"


def hash_password(plain: str) -> str:
    return _ph.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return _ph.verify(hashed, plain)
    except VerifyMismatchError:
        return False


def generate_opaque_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def hmac_lookup_hash(value: str) -> str:
    """Deterministic keyed HMAC-SHA256 for exact-match DB lookups on encrypted identifiers (e.g. National ID)."""
    key = get_settings().field_encryption_key.get_secret_value().encode("utf-8")
    normalized = value.strip().upper().encode("utf-8")
    return hmac.new(key, normalized, hashlib.sha256).hexdigest()


def _derive_aes_key() -> bytes:
    raw = get_settings().field_encryption_key.get_secret_value().encode("utf-8")
    return hashlib.sha256(raw).digest()


def encrypt_field(plaintext: str) -> str:
    """Envelope AES-256-GCM encryption returning base64(nonce || ciphertext || tag)."""
    aes = AESGCM(_derive_aes_key())
    nonce = os.urandom(12)
    ct = aes.encrypt(nonce, plaintext.encode("utf-8"), None)
    return base64.urlsafe_b64encode(nonce + ct).decode("ascii")


def decrypt_field(ciphertext_b64: str) -> str:
    aes = AESGCM(_derive_aes_key())
    raw = base64.urlsafe_b64decode(ciphertext_b64.encode("ascii"))
    nonce, ct = raw[:12], raw[12:]
    return aes.decrypt(nonce, ct, None).decode("utf-8")


def create_access_token(
    *,
    user_id: uuid.UUID,
    organization_id: uuid.UUID | None,
    session_id: uuid.UUID,
    token_version: int,
    roles: list[str],
    permissions: list[str],
) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "org": str(organization_id) if organization_id else None,
        "sid": str(session_id),
        "ver": token_version,
        "roles": roles,
        "perms": permissions,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=settings.jwt_access_ttl_seconds)).timestamp()),
        "typ": "access",
    }
    return jwt.encode(payload, settings.jwt_secret.get_secret_value(), algorithm=_JWT_ALG)


def decode_access_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=[_JWT_ALG],
        )
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationError("Access token has expired.") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthenticationError("Invalid access token.") from exc

    if payload.get("typ") != "access":
        raise AuthenticationError("Invalid token type.")
    return payload