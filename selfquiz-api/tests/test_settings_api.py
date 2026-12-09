from collections.abc import AsyncIterator

import anthropic
import httpx2
import pytest
from fastapi import APIRouter, FastAPI
from httpx import AsyncClient

from app import api_keys, settings
from app.api_keys import AnthropicClient
from app.auth import LOGIN_REQUIRED
from tests.support import TEST_PASSWORD, add_user, auth_app, client_for, logged_in_client

ANTHROPIC_KEY = "sk-ant-test-c3d4"

client_probe = APIRouter()


@client_probe.get("/probe/anthropic-key")
async def probe(client: AnthropicClient) -> dict[str, str]:
    return {"api_key": client.api_key}


def settings_app(engine) -> FastAPI:
    app = auth_app(engine)
    for router in (settings.router, client_probe):
        app.include_router(router, dependencies=LOGIN_REQUIRED)
    return app


@pytest.fixture
async def alice(engine, clock) -> AsyncIterator[AsyncClient]:
    async with logged_in_client(settings_app(engine)) as client:
        yield client


@pytest.fixture
async def bob(engine, clock) -> AsyncIterator[AsyncClient]:
    await add_user(engine, "bob")
    async with logged_in_client(settings_app(engine), "bob") as client:
        yield client


@pytest.fixture
def checked(monkeypatch) -> list[tuple[str, str]]:
    calls = []

    async def fake_check(provider: str, api_key: str) -> None:
        calls.append((provider, api_key))

    monkeypatch.setattr(api_keys, "check_key", fake_check)
    return calls


async def put(client: AsyncClient, api_key: str = ANTHROPIC_KEY, password: str | None = TEST_PASSWORD, provider: str = "anthropic"):
    return await client.put(f"/api/settings/api-keys/{provider}", json={"api_key": api_key, "password": password})


async def anthropic_status(client: AsyncClient) -> dict:
    response = await client.get("/api/settings/api-keys")
    assert response.status_code == 200
    [status] = response.json()
    assert status["provider"] == "anthropic"
    return status


def raise_on_check(monkeypatch, error: Exception) -> None:
    async def fake_check(provider: str, api_key: str) -> None:
        raise error

    monkeypatch.setattr(api_keys, "check_key", fake_check)


async def test_new_user_has_no_key(alice):
    status = await anthropic_status(alice)
    assert (status["configured"], status["last4"], status["updated_at"]) == (False, None, None)


async def test_saving_key_shows_only_last4(alice):
    response = await put(alice)
    assert response.status_code == 200
    assert (response.json()["configured"], response.json()["last4"]) == (True, "c3d4")
    assert response.json()["updated_at"]
    assert ANTHROPIC_KEY not in response.text
    assert ANTHROPIC_KEY not in (await alice.get("/api/settings/api-keys")).text


async def test_key_can_be_replaced(alice):
    assert (await put(alice)).status_code == 200
    assert (await put(alice, api_key="sk-ant-uus-zz99")).status_code == 200
    assert (await anthropic_status(alice))["last4"] == "zz99"


async def test_saving_same_key_again_keeps_it(alice):
    assert (await put(alice)).status_code == 200
    response = await put(alice)
    assert response.status_code == 200
    assert response.json()["last4"] == "c3d4"


@pytest.mark.parametrize(
    "password, code",
    [(None, "password_required_api_key"), ("", "password_required_api_key"), ("vale-parool!", "wrong_password")],
)
async def test_saving_key_without_valid_password_is_rejected(alice, password, code):
    response = await put(alice, password=password)
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == code
    assert (await anthropic_status(alice))["configured"] is False


@pytest.mark.parametrize("api_key", ["", "has space", "x" * 501])
async def test_invalid_key_value_is_rejected(alice, api_key):
    assert (await put(alice, api_key=api_key)).status_code == 422
    assert (await anthropic_status(alice))["configured"] is False


async def test_unknown_provider_is_rejected(alice):
    assert (await put(alice, provider="openai")).status_code == 422
    assert (await alice.post("/api/settings/api-keys/openai/check")).status_code == 422


async def test_keys_are_per_user(alice, bob):
    assert (await put(alice)).status_code == 200
    assert (await anthropic_status(bob))["configured"] is False
    assert (await bob.get("/probe/anthropic-key")).status_code == 409


async def test_requires_login(engine, clock):
    async with client_for(settings_app(engine)) as client:
        assert (await client.get("/api/settings/api-keys")).status_code == 401
        assert (await put(client)).status_code == 401
        assert (await client.post("/api/settings/api-keys/anthropic/check")).status_code == 401


async def test_check_uses_stored_key(alice, checked):
    assert (await put(alice)).status_code == 200
    assert (await alice.post("/api/settings/api-keys/anthropic/check")).status_code == 204
    assert checked == [("anthropic", ANTHROPIC_KEY)]


async def test_check_without_key_is_404(alice, checked):
    response = await alice.post("/api/settings/api-keys/anthropic/check")
    assert response.status_code == 404
    assert response.json()["detail"] == {"code": "api_key_missing", "params": {"provider": "anthropic"}}
    assert checked == []


@pytest.mark.parametrize(
    "error, status, code",
    [(api_keys.ApiKeyRejected(), 422, "api_key_invalid"), (api_keys.ProviderUnreachable(), 503, "provider_unreachable")],
)
async def test_check_failures_are_reported(alice, monkeypatch, error, status, code):
    assert (await put(alice)).status_code == 200
    raise_on_check(monkeypatch, error)
    response = await alice.post("/api/settings/api-keys/anthropic/check")
    assert response.status_code == status
    assert response.json()["detail"] == {"code": code, "params": {"provider": "anthropic"}}


async def test_claude_client_uses_stored_key(alice):
    assert (await put(alice)).status_code == 200
    assert (await alice.get("/probe/anthropic-key")).json() == {"api_key": ANTHROPIC_KEY}


async def test_claude_client_without_key_is_conflict(alice):
    response = await alice.get("/probe/anthropic-key")
    assert response.status_code == 409
    assert response.json()["detail"] == {"code": "api_key_missing", "params": {"provider": "anthropic"}}


def anthropic_status_error(cls: type[anthropic.APIStatusError], status_code: int) -> anthropic.APIStatusError:
    request = httpx2.Request("GET", "https://api.anthropic.com/v1/models")
    return cls("x", response=httpx2.Response(status_code, request=request), body=None)


def fake_anthropic(error: Exception | None) -> type:
    class FakeAnthropic:
        def __init__(self, **kwargs) -> None:
            self.models = self

        async def list(self, **kwargs) -> list:
            if error:
                raise error
            return []

        async def close(self) -> None:
            pass

    return FakeAnthropic


@pytest.mark.parametrize(
    "error, expected",
    [
        (None, None),
        (anthropic_status_error(anthropic.AuthenticationError, 401), api_keys.ApiKeyRejected),
        (anthropic_status_error(anthropic.PermissionDeniedError, 403), api_keys.ApiKeyRejected),
        (anthropic_status_error(anthropic.InternalServerError, 500), api_keys.ProviderUnreachable),
        (anthropic.APIConnectionError(request=httpx2.Request("GET", "https://api.anthropic.com")), api_keys.ProviderUnreachable),
    ],
)
async def test_anthropic_check_maps_errors(monkeypatch, error, expected):
    monkeypatch.setattr(api_keys, "AsyncAnthropic", fake_anthropic(error))
    if expected is None:
        await api_keys.check_anthropic(ANTHROPIC_KEY)
    else:
        with pytest.raises(expected):
            await api_keys.check_anthropic(ANTHROPIC_KEY)
