import io
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pypdf import PdfWriter
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app import auth
from app.db import get_sessions, make_engine
from app.models import Base, User
from app.passwords import hash_password

TEST_PASSWORD = "salajane!1"
TEST_USERNAME = "alice"
START = datetime(2026, 12, 9, 12, 0, 0)


class Clock:
    def __init__(self) -> None:
        self.now = START

    def advance(self, delta: timedelta) -> None:
        self.now += delta


async def create_engine_at(path: Path) -> AsyncEngine:
    engine = make_engine(f"sqlite+aiosqlite:///{path.as_posix()}")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    return engine


async def add_user(engine: AsyncEngine, username: str = TEST_USERNAME) -> int:
    async with AsyncSession(engine) as session:
        user = User(username=username, password_hash=hash_password(TEST_PASSWORD))
        session.add(user)
        await session.flush()
        user_id = user.id
        await session.commit()
        return user_id


def use_engine(app: FastAPI, engine: AsyncEngine) -> None:
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    app.dependency_overrides[get_sessions] = lambda: sessions


def client_for(app: FastAPI) -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def auth_app(engine: AsyncEngine) -> FastAPI:
    app = FastAPI()
    app.include_router(auth.router)
    use_engine(app, engine)
    return app


async def log_in(client: AsyncClient, username: str = TEST_USERNAME) -> None:
    response = await client.post("/api/auth/login", json={"username": username, "password": TEST_PASSWORD})
    assert response.status_code == 200


@asynccontextmanager
async def logged_in_client(app: FastAPI, username: str = TEST_USERNAME) -> AsyncIterator[AsyncClient]:
    async with client_for(app) as client:
        await log_in(client, username)
        yield client


def pdf_bytes(pages: int = 1, password: str | None = None) -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(200, 200)
    if password is not None:
        writer.encrypt(password, "owner", algorithm="RC4-128")
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()
