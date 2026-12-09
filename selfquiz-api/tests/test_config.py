import pytest
from pydantic import ValidationError

from app.config import Settings


@pytest.fixture
def environment(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite:///test.db")
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "false")
    return monkeypatch


def invalid_fields(error: ValidationError) -> set[str]:
    return {str(item["loc"][0]) for item in error.errors()}


def test_valid_settings_are_read_from_environment(environment):
    settings = Settings()
    assert settings.database_url == "sqlite+aiosqlite:///test.db"
    assert settings.session_cookie_secure is False


def test_anthropic_key_is_not_a_setting(environment):
    environment.setenv("ANTHROPIC_API_KEY", "sk-test")
    assert "sk-test" not in repr(Settings())


def test_all_missing_settings_are_reported_at_once(environment):
    environment.delenv("DATABASE_URL")
    environment.delenv("SESSION_COOKIE_SECURE")
    with pytest.raises(ValidationError) as error:
        Settings()
    assert invalid_fields(error.value) == {"database_url", "session_cookie_secure"}


@pytest.mark.parametrize("value", ["", "   "])
def test_blank_database_url_is_rejected(environment, value):
    environment.setenv("DATABASE_URL", value)
    with pytest.raises(ValidationError) as error:
        Settings()
    assert invalid_fields(error.value) == {"database_url"}


@pytest.mark.parametrize("value", ["yes", "1", "True", ""])
def test_cookie_secure_accepts_only_true_or_false(environment, value):
    environment.setenv("SESSION_COOKIE_SECURE", value)
    with pytest.raises(ValidationError) as error:
        Settings()
    assert invalid_fields(error.value) == {"session_cookie_secure"}


def test_cookie_secure_can_be_enabled(environment):
    environment.setenv("SESSION_COOKIE_SECURE", "true")
    assert Settings().session_cookie_secure is True
