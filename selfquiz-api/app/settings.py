from datetime import datetime

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field

from app import api_keys
from app.api_keys import PROVIDERS, Provider, stored_api_key
from app.auth import CurrentUserDep, require_password
from app.db import Db
from app.errors import http_error
from app.models import ApiKey

router = APIRouter(prefix="/api/settings", tags=["settings"])


class ApiKeyStatus(BaseModel):
    provider: Provider
    configured: bool
    last4: str | None
    updated_at: datetime | None


class ApiKeyUpdate(BaseModel):
    api_key: str = Field(min_length=1, max_length=500, pattern=r"^\S+$")
    password: str | None = None


def last4(api_key: str) -> str:
    return api_key[-4:]


def status(provider: str, entry: ApiKey | None) -> ApiKeyStatus:
    if entry is None:
        return ApiKeyStatus(provider=provider, configured=False, last4=None, updated_at=None)
    return ApiKeyStatus(provider=provider, configured=True, last4=last4(entry.api_key), updated_at=entry.updated_at)


@router.get("/api-keys")
async def get_api_keys(user: CurrentUserDep, db: Db) -> list[ApiKeyStatus]:
    return [status(provider, await stored_api_key(db, user.id, provider)) for provider in PROVIDERS]


@router.put("/api-keys/{provider}")
async def update_api_key(provider: Provider, body: ApiKeyUpdate, user: CurrentUserDep, db: Db) -> ApiKeyStatus:
    require_password(user, body.password, "password_required_api_key")
    entry = await stored_api_key(db, user.id, provider)
    if entry is not None and entry.api_key == body.api_key:
        return status(provider, entry)
    if entry is None:
        entry = ApiKey(user_id=user.id, provider=provider, api_key=body.api_key)
        db.add(entry)
    else:
        entry.api_key = body.api_key
    await db.commit()
    await db.refresh(entry)
    return status(provider, entry)


@router.post("/api-keys/{provider}/check", status_code=204)
async def check_api_key(provider: Provider, user: CurrentUserDep, db: Db) -> Response:
    entry = await stored_api_key(db, user.id, provider)
    if entry is None:
        raise http_error(404, "api_key_missing", provider=provider)
    try:
        await api_keys.check_key(provider, entry.api_key)
    except api_keys.ApiKeyRejected:
        raise http_error(422, "api_key_invalid", provider=provider)
    except api_keys.ProviderUnreachable:
        raise http_error(503, "provider_unreachable", provider=provider)
    return Response(status_code=204)
