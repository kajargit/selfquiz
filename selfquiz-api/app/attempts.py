from datetime import datetime
from typing import Annotated

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.auth import CurrentUserDep
from app.db import Db
from app.errors import http_error
from app.models import Attempt, AttemptAnswer, Question, Quiz
from app.quizzes import AnswerOut, AttemptMode, AttemptOut, QuestionOut, owned_quiz

router = APIRouter(prefix="/api", tags=["attempts"])


class AttemptCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: AttemptMode = "all"


class AnswerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chosen_index: Annotated[int, Field(ge=0, le=3)] | None


class AttemptQuiz(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    topic: str | None
    tags: list[str] = Field(validation_alias="tag_names")


class AttemptSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    mode: AttemptMode
    started_at: datetime
    finished_at: datetime | None
    answered: int
    correct: int
    total: int
    quiz: AttemptQuiz


class AttemptDetail(AttemptSummary):
    answers: list[AnswerOut]
    questions: list[QuestionOut]


def repeat_question_ids(quiz: Quiz) -> list[int]:
    finished = [attempt for attempt in quiz.attempts if attempt.finished_at is not None]
    if not finished:
        raise http_error(409, "nothing_to_repeat")
    missed = {answer.question_id for answer in finished[-1].answers if not answer.is_correct}
    question_ids = [question_id for question_id in finished[-1].question_ids if question_id in missed]
    if not question_ids:
        raise http_error(409, "nothing_to_repeat")
    return question_ids


@router.post("/quizzes/{quiz_id}/attempts", status_code=201, response_model=AttemptOut)
async def start_attempt(quiz_id: int, body: AttemptCreate, user: CurrentUserDep, db: Db) -> Attempt:
    quiz = await owned_quiz(db, user, quiz_id)
    if body.mode == "wrong":
        question_ids = repeat_question_ids(quiz)
    else:
        question_ids = [question.id for question in quiz.questions]
    if quiz.attempt is not None:
        quiz.attempts.remove(quiz.attempt)
    attempt = Attempt(mode=body.mode, question_ids=question_ids, answers=[])
    quiz.attempts.append(attempt)
    await db.commit()
    await db.refresh(attempt, ["started_at"])
    return attempt


@router.put("/attempts/{attempt_id}/answers/{question_id}", response_model=AttemptOut)
async def answer_question(attempt_id: int, question_id: int, body: AnswerIn, user: CurrentUserDep, db: Db) -> Attempt:
    attempt = await db.scalar(
        select(Attempt).join(Quiz).where(Attempt.id == attempt_id, Quiz.user_id == user.id)
    )
    if attempt is None:
        raise http_error(404, "attempt_not_found", attempt_id=attempt_id)
    if attempt.finished_at is not None:
        raise http_error(409, "attempt_finished")
    if question_id not in attempt.question_ids:
        raise http_error(422, "question_not_in_attempt", question_id=question_id)
    if any(answer.question_id == question_id for answer in attempt.answers):
        raise http_error(409, "already_answered", question_id=question_id)
    correct_index = await db.scalar(select(Question.correct_index).where(Question.id == question_id))
    attempt.answers.append(
        AttemptAnswer(
            question_id=question_id,
            chosen_index=body.chosen_index,
            is_correct=body.chosen_index is not None and body.chosen_index == correct_index,
        )
    )
    if len(attempt.answers) == len(attempt.question_ids):
        attempt.finished_at = func.now()
    await db.commit()
    await db.refresh(attempt, ["finished_at"])
    return attempt


@router.get("/attempts", response_model=list[AttemptSummary])
async def list_attempts(user: CurrentUserDep, db: Db) -> list[Attempt]:
    result = await db.scalars(
        select(Attempt)
        .join(Quiz)
        .where(Quiz.user_id == user.id)
        .order_by(Attempt.started_at.desc(), Attempt.id.desc())
        .options(selectinload(Attempt.quiz))
    )
    return list(result)


@router.get("/attempts/{attempt_id}", response_model=AttemptDetail)
async def get_attempt(attempt_id: int, user: CurrentUserDep, db: Db) -> Attempt:
    attempt = await db.scalar(
        select(Attempt)
        .join(Quiz)
        .where(Attempt.id == attempt_id, Quiz.user_id == user.id)
        .options(selectinload(Attempt.quiz).selectinload(Quiz.questions))
    )
    if attempt is None:
        raise http_error(404, "attempt_not_found", attempt_id=attempt_id)
    return attempt
