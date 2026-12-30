from __future__ import annotations

import base64
import hashlib
import os
from functools import lru_cache
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "FlowForge"
    environment: str = "development"
    debug: bool = True
    api_v1_prefix: str = "/api"

    database_url: str = "postgresql+psycopg://flowforge_app:change_me@localhost:5432/flowforge"

    jwt_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    credentials_encryption_key: str = ""

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    default_execution_timeout_seconds: int = 60
    default_node_timeout_seconds: int = 30
    max_delay_seconds: int = 60
    scheduler_enabled: bool = True
    scheduler_poll_seconds: int = 15
    allow_private_http_targets: bool = False
    webhook_rate_limit_per_minute: int = 60

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""
    smtp_use_tls: bool = True

    public_backend_url: str = "http://localhost:8000"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def normalize_cors(cls, value: object) -> str:
        if isinstance(value, list):
            return ",".join(str(v).strip() for v in value if str(v).strip())
        return str(value or "")

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    def resolve_jwt_secret(self) -> str:
        key = self.jwt_secret_key.strip()
        placeholder_prefixes = ("replace_with_", "change_me")
        if key and not key.startswith(placeholder_prefixes):
            return key
        if self.is_production:
            raise RuntimeError("JWT_SECRET_KEY must be set to a strong random value in production.")
        # Deterministic dev-only fallback derived from process environment so local dev boots cleanly
        # without hardcoding a real secret; production strictly rejects missing keys.
        seed = f"flowforge-dev-ephemeral-{os.getlogin() if hasattr(os, 'getlogin') else 'local'}"
        return hashlib.sha256(seed.encode("utf-8")).hexdigest()

    def resolve_fernet_key(self) -> bytes:
        raw = self.credentials_encryption_key.strip()
        placeholder_prefixes = ("replace_with_", "change_me")
        if raw and not raw.startswith(placeholder_prefixes):
            return raw.encode("utf-8")
        if self.is_production:
            raise RuntimeError(
                "CREDENTIALS_ENCRYPTION_KEY must be set to a valid Fernet key in production."
            )
        # Derive a stable dev-only Fernet key from jwt secret so local dev works smoothly
        digest = hashlib.sha256(f"fernet:{self.resolve_jwt_secret()}".encode("utf-8")).digest()
        return base64.urlsafe_b64encode(digest)


@lru_cache
def get_settings() -> Settings:
    return Settings()
