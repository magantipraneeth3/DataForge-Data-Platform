import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_production_settings_reject_weak_jwt_secret() -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        Settings(
            _env_file=None,
            app_env="production",
            debug=False,
            database_url="postgresql+asyncpg://localhost/dataforge",
            jwt_secret_key="short-secret",
        )


def test_production_settings_accept_strong_secret() -> None:
    settings = Settings(
        _env_file=None,
        app_env="production",
        debug=False,
        database_url="postgresql+asyncpg://localhost/dataforge",
        jwt_secret_key="a" * 64,
    )

    assert settings.jwt_secret_key == "a" * 64


def test_production_settings_reject_debug_mode() -> None:
    with pytest.raises(ValidationError, match="DEBUG"):
        Settings(
            _env_file=None,
            app_env="production",
            debug=True,
            database_url="postgresql+asyncpg://localhost/dataforge",
            jwt_secret_key="a" * 64,
        )


@pytest.mark.parametrize(
    ("database_url", "expected"),
    [
        (
            "postgres://user:password@host:5432/dataforge",
            "postgresql+asyncpg://user:password@host:5432/dataforge",
        ),
        (
            "postgresql://user:password@host:5432/dataforge",
            "postgresql+asyncpg://user:password@host:5432/dataforge",
        ),
        (
            "postgresql+asyncpg://user:password@host:5432/dataforge",
            "postgresql+asyncpg://user:password@host:5432/dataforge",
        ),
        (
            "postgresql://user:password@host:5432/dataforge?sslmode=require&channel_binding=require",
            "postgresql+asyncpg://user:password@host:5432/dataforge?ssl=verify-full",
        ),
        (
            "postgresql://user:password@host:5432/dataforge?sslmode=verify-ca&channel_binding=require",
            "postgresql+asyncpg://user:password@host:5432/dataforge?ssl=verify-ca",
        ),
    ],
)
def test_settings_normalize_hosted_postgres_url(database_url: str, expected: str) -> None:
    settings = Settings(
        _env_file=None,
        database_url=database_url,
        jwt_secret_key="a" * 64,
    )

    assert settings.database_url == expected
