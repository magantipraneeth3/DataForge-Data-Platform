import ssl
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import certifi
from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[3]


def database_connect_args(database_url: str) -> dict[str, object]:
    """Build asyncpg TLS options using the installed public CA bundle.

    asyncpg's ``ssl=verify-full`` string looks for ``~/.postgresql/root.crt``.
    Containers do not have that user-specific file, so pass an explicit context
    backed by certifi instead. Hostname and certificate checks stay enabled.
    """
    ssl_mode = dict(parse_qsl(urlsplit(database_url).query)).get("ssl", "").lower()
    if ssl_mode not in {"require", "verify-ca", "verify-full"}:
        return {}

    context = ssl.create_default_context(cafile=certifi.where())
    if ssl_mode == "verify-ca":
        context.check_hostname = False
    return {"ssl": context}


class Settings(BaseSettings):
    app_name: str = "DataForge"
    app_env: str = "development"
    debug: bool = False
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    database_url: str

    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30

    redis_url: str = "redis://localhost:6379/0"

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        extra="ignore",
    )

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_postgres_url(cls, value: str) -> str:
        """Accept hosted PostgreSQL URLs and map SSL options for asyncpg."""
        if not isinstance(value, str):
            return value

        if value.startswith("postgres://"):
            value = "postgresql+asyncpg://" + value.removeprefix("postgres://")
        elif value.startswith("postgresql://"):
            value = "postgresql+asyncpg://" + value.removeprefix("postgresql://")

        parts = urlsplit(value)
        query = parse_qsl(parts.query, keep_blank_values=True)
        has_ssl = any(name == "ssl" for name, _ in query)
        normalized_query: list[tuple[str, str]] = []
        for name, option in query:
            if name == "channel_binding":
                # asyncpg does not accept this libpq-only connection option.
                continue
            if name == "sslmode":
                if not has_ssl:
                    ssl_option = "verify-full" if option == "require" else option
                    normalized_query.append(("ssl", ssl_option))
                continue
            normalized_query.append((name, option))

        if normalized_query != query:
            value = urlunsplit(
                (
                    parts.scheme,
                    parts.netloc,
                    parts.path,
                    urlencode(normalized_query),
                    parts.fragment,
                )
            )
        return value

    @model_validator(mode="after")
    def validate_production_security(self):
        if self.app_env.strip().lower() not in {"prod", "production"}:
            return self

        if self.debug:
            raise ValueError("DEBUG must be false in production.")

        secret = self.jwt_secret_key.strip()
        if len(secret.encode("utf-8")) < 32 or secret.lower().startswith("replace-"):
            raise ValueError(
                "JWT_SECRET_KEY must contain at least 32 bytes of random data in production."
            )

        if self.jwt_algorithm not in {"HS256", "HS384", "HS512"}:
            raise ValueError("JWT_ALGORITHM must use a supported HMAC algorithm.")

        return self


settings = Settings()
