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
