from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import attempts, auth, materials, quizzes, settings, tags
from app.auth import LOGIN_REQUIRED
from app.config import get_settings
from app.db import get_engine


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    get_settings()
    yield
    await get_engine().dispose()


app = FastAPI(title="Selfquiz API", lifespan=lifespan)
app.include_router(auth.router)
for protected_router in (
    attempts.router,
    materials.router,
    quizzes.router,
    quizzes.topics_router,
    settings.router,
    tags.router,
):
    app.include_router(protected_router, dependencies=LOGIN_REQUIRED)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
