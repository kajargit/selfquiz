import asyncio
import random
from collections.abc import Sequence
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.auth import CurrentUserDep, Language

from app.api_keys import AnthropicClient
from app.claude import (
    OPTION_COUNT,
    PRICES_CHECKED,
    Difficulty,
    GeneratedQuestion,
    QuizRequest,
    estimate_quiz,
    generate_quiz,
)
from app.db import Db
from app.errors import http_error
from app.materials import find_material, read_source
from app.models import Material, Question, Quiz, User
from app.tags import MAX_TAGS_PER_QUIZ, TagName, resolve_tags

router = APIRouter(prefix="/api/quizzes", tags=["quizzes"])
topics_router = APIRouter(prefix="/api/topics", tags=["quizzes"])


Text200 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
AttemptMode = Literal["all", "wrong"]
Instructions = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


PageNumber = Annotated[int, Field(ge=1)]


class QuizEstimateRequest(BaseModel):
    topic: Text200 | None = None
    material_id: int | None = None
    page_from: PageNumber | None = None
    page_to: PageNumber | None = None
    question_count: Annotated[int, Field(ge=1, le=20)]
    language: Language
    difficulty: Difficulty = "intermediate"
    instructions: Instructions | None = None

    @model_validator(mode="after")
    def check_source(self) -> "QuizEstimateRequest":
        if self.topic is None and self.material_id is None:
            raise ValueError("topic or material_id is required")
        if self.material_id is None and (self.page_from is not None or self.page_to is not None):
            raise ValueError("pages need material_id")
        return self


class QuizCreate(QuizEstimateRequest):
    title: Text200


class EstimateOut(BaseModel):
    input_tokens: int
    output_tokens_min: int
    output_tokens_max: int
    context_window: int
    fits: bool
    cost_min_usd: float
    cost_max_usd: float
    prices_checked: str


class MaterialRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class QuestionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    position: int
    text: str
    options: list[str]
    correct_index: int
    explanations: list[str]


class AnswerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    question_id: int
    chosen_index: int | None
    is_correct: bool


class AttemptOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    mode: AttemptMode
    question_ids: list[int]
    started_at: datetime
    finished_at: datetime | None
    answers: list[AnswerOut]


class AttemptResult(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    answered: int
    correct: int
    total: int
    finished: bool


class QuizSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    topic: str | None
    material: MaterialRef | None
    language: str
    question_count: int
    difficulty: Difficulty
    model: str
    created_at: datetime
    tags: list[str] = Field(validation_alias="tag_names")
    last_result: AttemptResult | None = Field(validation_alias="last_attempt")


class QuizUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Text200 | None = None
    tags: Annotated[list[TagName], Field(max_length=MAX_TAGS_PER_QUIZ)] | None = None

    @field_validator("title", "tags", mode="before")
    @classmethod
    def reject_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("must not be null")
        return value


class QuizOut(QuizSummary):
    instructions: str | None
    questions: list[QuestionOut]
    attempt: AttemptOut | None


def shuffled(question: GeneratedQuestion, order: Sequence[int]) -> GeneratedQuestion:
    return GeneratedQuestion(
        text=question.text,
        options=[question.options[index] for index in order],
        correct_index=list(order).index(question.correct_index),
        explanations=[question.explanations[index] for index in order],
    )


def random_order() -> list[int]:
    return random.sample(range(OPTION_COUNT), OPTION_COUNT)


async def owned_quiz(db: AsyncSession, user: User, quiz_id: int) -> Quiz:
    quiz = await db.scalar(
        select(Quiz).where(Quiz.id == quiz_id, Quiz.user_id == user.id).options(selectinload(Quiz.questions))
    )
    if quiz is None:
        raise http_error(404, "quiz_not_found", quiz_id=quiz_id)
    return quiz


@router.get("", response_model=list[QuizSummary])
async def list_quizzes(user: CurrentUserDep, db: Db) -> list[Quiz]:
    result = await db.scalars(
        select(Quiz).where(Quiz.user_id == user.id).order_by(Quiz.created_at.desc(), Quiz.id.desc())
    )
    return list(result)


@router.get("/{quiz_id}", response_model=QuizOut)
async def get_quiz(quiz_id: int, user: CurrentUserDep, db: Db) -> Quiz:
    return await owned_quiz(db, user, quiz_id)


@router.patch("/{quiz_id}", response_model=QuizOut)
async def update_quiz(quiz_id: int, body: QuizUpdate, user: CurrentUserDep, db: Db) -> Quiz:
    quiz = await owned_quiz(db, user, quiz_id)
    if body.title is not None:
        quiz.title = body.title
    if body.tags is not None:
        quiz.tags = await resolve_tags(db, user.id, body.tags)
    await db.commit()
    return quiz


@router.delete("/{quiz_id}", status_code=204)
async def delete_quiz(quiz_id: int, user: CurrentUserDep, db: Db) -> Response:
    result = await db.execute(delete(Quiz).where(Quiz.id == quiz_id, Quiz.user_id == user.id))
    if result.rowcount == 0:
        raise http_error(404, "quiz_not_found", quiz_id=quiz_id)
    await db.commit()
    return Response(status_code=204)


async def quiz_request(db: AsyncSession, user: User, body: QuizEstimateRequest) -> tuple[Material | None, QuizRequest]:
    material = None if body.material_id is None else await find_material(db, user, body.material_id)
    source = (
        None
        if material is None
        else await asyncio.to_thread(read_source, material, body.page_from, body.page_to)
    )
    request = QuizRequest(
        topic=body.topic,
        question_count=body.question_count,
        language=body.language,
        difficulty=body.difficulty,
        instructions=body.instructions or None,
        material=source,
    )
    return material, request


@router.post("/estimate", response_model=EstimateOut)
async def estimate(body: QuizEstimateRequest, user: CurrentUserDep, db: Db, client: AnthropicClient) -> EstimateOut:
    _, request = await quiz_request(db, user, body)
    result = await estimate_quiz(client, request)
    return EstimateOut(
        input_tokens=result.input_tokens,
        output_tokens_min=result.output_tokens_min,
        output_tokens_max=result.output_tokens_max,
        context_window=result.context_window,
        fits=result.fits,
        cost_min_usd=result.cost_min_usd,
        cost_max_usd=result.cost_max_usd,
        prices_checked=PRICES_CHECKED,
    )


@router.post("", status_code=201, response_model=QuizOut)
async def create_quiz(body: QuizCreate, user: CurrentUserDep, db: Db, client: AnthropicClient) -> Quiz:
    material, request = await quiz_request(db, user, body)
    instructions = request.instructions
    if material is not None:
        estimate = await estimate_quiz(client, request)
        if not estimate.fits:
            raise http_error(
                422,
                "material_too_long",
                input_tokens=estimate.input_tokens,
                context_window=estimate.context_window,
            )
    generation = await generate_quiz(client, request)
    questions = [shuffled(question, random_order()) for question in generation.questions]
    quiz = Quiz(
        user_id=user.id,
        title=body.title,
        topic=body.topic,
        material=material,
        language=body.language,
        question_count=body.question_count,
        difficulty=body.difficulty,
        instructions=instructions,
        model=generation.model,
        tags=[],
        attempts=[],
        questions=[
            Question(
                position=position,
                text=question.text,
                options=question.options,
                correct_index=question.correct_index,
                explanations=question.explanations,
            )
            for position, question in enumerate(questions, start=1)
        ],
    )
    db.add(quiz)
    await db.commit()
    await db.refresh(quiz, ["created_at"])
    return quiz


@topics_router.get("", response_model=list[str])
async def list_topics(user: CurrentUserDep, db: Db) -> list[str]:
    result = await db.scalars(
        select(Quiz.topic)
        .where(Quiz.user_id == user.id, Quiz.topic.is_not(None))
        .group_by(Quiz.topic)
        .order_by(func.max(Quiz.created_at).desc(), func.max(Quiz.id).desc())
    )
    return list(result)
