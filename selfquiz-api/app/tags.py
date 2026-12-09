from typing import Annotated

from fastapi import APIRouter
from pydantic import StringConstraints
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import CurrentUserDep
from app.db import Db
from app.models import Tag, quiz_tags

TAG_MAX_LENGTH = 50
MAX_TAGS_PER_QUIZ = 10

TagName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=TAG_MAX_LENGTH)]

router = APIRouter(prefix="/api/tags", tags=["tags"])


def tag_key(name: str) -> str:
    return name.casefold()


async def resolve_tags(db: AsyncSession, user_id: int, names: list[str]) -> list[Tag]:
    names_by_key: dict[str, str] = {}
    for name in names:
        names_by_key.setdefault(tag_key(name), name)
    existing = {
        tag.key: tag
        for tag in await db.scalars(select(Tag).where(Tag.user_id == user_id, Tag.key.in_(names_by_key)))
    }
    return [
        existing.get(key) or Tag(user_id=user_id, name=name, key=key) for key, name in sorted(names_by_key.items())
    ]


@router.get("", response_model=list[str])
async def list_tags(user: CurrentUserDep, db: Db) -> list[str]:
    used = select(quiz_tags.c.tag_id)
    result = await db.scalars(
        select(Tag.name).where(Tag.user_id == user.id, Tag.id.in_(used)).order_by(Tag.key)
    )
    return list(result)
