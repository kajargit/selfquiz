from collections.abc import AsyncIterator

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.main import app
from app.models import Attempt, AttemptAnswer, Question, Quiz, User
from tests.support import TEST_USERNAME, add_user, client_for, logged_in_client, use_engine

CORRECT_INDEXES = (0, 1, 2)


@pytest.fixture
async def client(engine) -> AsyncIterator[AsyncClient]:
    use_engine(app, engine)
    async with logged_in_client(app) as client:
        yield client
    app.dependency_overrides.clear()


async def add_quiz(engine: AsyncEngine, username: str = TEST_USERNAME) -> tuple[int, list[int]]:
    async with AsyncSession(engine) as session:
        user_id = await session.scalar(select(User.id).where(User.username == username))
        quiz = Quiz(
            user_id=user_id,
            title="Fotosüntees",
            topic="Fotosüntees",
            language="et",
            question_count=len(CORRECT_INDEXES),
            difficulty="intermediate",
            model="claude-opus-5-5",
            questions=[
                Question(
                    position=position,
                    text=f"Küsimus {position}?",
                    options=["A", "B", "C", "D"],
                    correct_index=correct_index,
                    explanations=["a", "b", "c", "d"],
                )
                for position, correct_index in enumerate(CORRECT_INDEXES, start=1)
            ],
        )
        session.add(quiz)
        await session.flush()
        result = quiz.id, [question.id for question in quiz.questions]
        await session.commit()
        return result


async def count(engine: AsyncEngine, model: type) -> int:
    async with AsyncSession(engine) as session:
        return await session.scalar(select(func.count()).select_from(model))


async def start(client: AsyncClient, quiz_id: int, mode: str = "all") -> dict:
    response = await client.post(f"/api/quizzes/{quiz_id}/attempts", json={"mode": mode})
    assert response.status_code == 201
    return response.json()


async def answer(client: AsyncClient, attempt_id: int, question_id: int, chosen_index: int | None):
    return await client.put(
        f"/api/attempts/{attempt_id}/answers/{question_id}", json={"chosen_index": chosen_index}
    )


async def finish(client: AsyncClient, attempt: dict, chosen: list[int | None]) -> dict:
    result = {}
    for question_id, chosen_index in zip(attempt["question_ids"], chosen, strict=True):
        response = await answer(client, attempt["id"], question_id, chosen_index)
        assert response.status_code == 200
        result = response.json()
    return result


async def test_attempt_endpoints_require_login(engine):
    use_engine(app, engine)
    async with client_for(app) as anonymous:
        responses = [
            await anonymous.post("/api/quizzes/1/attempts", json={}),
            await anonymous.put("/api/attempts/1/answers/1", json={"chosen_index": 0}),
            await anonymous.get("/api/attempts"),
            await anonymous.get("/api/attempts/1"),
        ]
    app.dependency_overrides.clear()
    assert [response.status_code for response in responses] == [401, 401, 401, 401]


async def test_new_attempt_contains_all_questions_in_order(client, engine):
    quiz_id, question_ids = await add_quiz(engine)

    response = await client.post(f"/api/quizzes/{quiz_id}/attempts", json={})

    assert response.status_code == 201
    attempt = response.json()
    assert attempt["question_ids"] == question_ids
    assert attempt["mode"] == "all"
    assert attempt["started_at"]
    assert attempt["finished_at"] is None
    assert attempt["answers"] == []


async def test_answer_is_saved_and_checked_by_server(client, engine):
    quiz_id, question_ids = await add_quiz(engine)
    attempt = await start(client, quiz_id)

    right = await answer(client, attempt["id"], question_ids[0], 0)
    wrong = await answer(client, attempt["id"], question_ids[1], 3)

    assert right.status_code == 200
    assert wrong.json()["answers"] == [
        {"question_id": question_ids[0], "chosen_index": 0, "is_correct": True},
        {"question_id": question_ids[1], "chosen_index": 3, "is_correct": False},
    ]
    assert wrong.json()["finished_at"] is None


async def test_revealed_question_counts_as_wrong(client, engine):
    quiz_id, question_ids = await add_quiz(engine)
    attempt = await start(client, quiz_id)

    response = await answer(client, attempt["id"], question_ids[0], None)

    assert response.json()["answers"] == [{"question_id": question_ids[0], "chosen_index": None, "is_correct": False}]


async def test_last_answer_finishes_attempt(client, engine):
    quiz_id, _ = await add_quiz(engine)
    attempt = await start(client, quiz_id)

    finished = await finish(client, attempt, [0, 1, None])

    assert finished["finished_at"]


async def test_second_answer_to_same_question_is_rejected(client, engine):
    quiz_id, question_ids = await add_quiz(engine)
    attempt = await start(client, quiz_id)
    await answer(client, attempt["id"], question_ids[0], 3)

    response = await answer(client, attempt["id"], question_ids[0], 0)

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "already_answered"
    assert await count(engine, AttemptAnswer) == 1


async def test_answer_to_finished_attempt_is_rejected(client, engine):
    quiz_id, question_ids = await add_quiz(engine)
    attempt = await start(client, quiz_id)
    await finish(client, attempt, [3, 3, 3])
    retry = await start(client, quiz_id, "wrong")

    response = await answer(client, attempt["id"], question_ids[0], 0)

    assert retry["id"] != attempt["id"]
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "attempt_finished"


async def test_question_outside_attempt_is_rejected(client, engine):
    quiz_id, _ = await add_quiz(engine)
    _, other_question_ids = await add_quiz(engine)
    attempt = await start(client, quiz_id)

    response = await answer(client, attempt["id"], other_question_ids[0], 0)

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "question_not_in_attempt"


@pytest.mark.parametrize("payload", [{}, {"chosen_index": 4}, {"chosen_index": -1}, {"chosen_index": 0, "x": 1}])
async def test_invalid_answer_is_rejected(client, engine, payload):
    quiz_id, question_ids = await add_quiz(engine)
    attempt = await start(client, quiz_id)

    response = await client.put(f"/api/attempts/{attempt['id']}/answers/{question_ids[0]}", json=payload)

    assert response.status_code == 422
    assert await count(engine, AttemptAnswer) == 0


async def test_unknown_attempt_returns_404(client):
    response = await answer(client, 999, 1, 0)

    assert response.status_code == 404
    assert response.json()["detail"] == {"code": "attempt_not_found", "params": {"attempt_id": 999}}


async def test_other_users_attempt_is_not_found(client, engine):
    await add_user(engine, "bob")
    quiz_id, question_ids = await add_quiz(engine, username="bob")
    async with logged_in_client(app, "bob") as bob:
        attempt = await start(bob, quiz_id)

    response = await answer(client, attempt["id"], question_ids[0], 0)

    assert response.status_code == 404
    assert await count(engine, AttemptAnswer) == 0


async def test_attempt_for_other_users_quiz_is_not_started(client, engine):
    await add_user(engine, "bob")
    quiz_id, _ = await add_quiz(engine, username="bob")

    response = await client.post(f"/api/quizzes/{quiz_id}/attempts", json={})

    assert response.status_code == 404
    assert await count(engine, Attempt) == 0


async def test_invalid_mode_is_rejected(client, engine):
    quiz_id, _ = await add_quiz(engine)

    response = await client.post(f"/api/quizzes/{quiz_id}/attempts", json={"mode": "random"})

    assert response.status_code == 422


async def test_unfinished_attempt_is_shown_with_quiz(client, engine):
    quiz_id, question_ids = await add_quiz(engine)
    attempt = await start(client, quiz_id)
    await answer(client, attempt["id"], question_ids[0], 0)

    quiz = (await client.get(f"/api/quizzes/{quiz_id}")).json()

    assert quiz["attempt"]["id"] == attempt["id"]
    assert quiz["attempt"]["answers"] == [{"question_id": question_ids[0], "chosen_index": 0, "is_correct": True}]


async def test_finished_attempt_is_not_shown_with_quiz(client, engine):
    quiz_id, _ = await add_quiz(engine)
    await finish(client, await start(client, quiz_id), [0, 1, 2])

    quiz = (await client.get(f"/api/quizzes/{quiz_id}")).json()

    assert quiz["attempt"] is None


async def test_starting_again_replaces_unfinished_attempt_and_keeps_finished(client, engine):
    quiz_id, question_ids = await add_quiz(engine)
    await finish(client, await start(client, quiz_id), [0, 1, 2])
    unfinished = await start(client, quiz_id)
    await answer(client, unfinished["id"], question_ids[0], 0)

    new = await start(client, quiz_id)

    assert new["id"] != unfinished["id"]
    assert await count(engine, Attempt) == 2
    assert await count(engine, AttemptAnswer) == 3


async def test_repeat_contains_wrong_and_revealed_questions_of_last_finished_attempt(client, engine):
    quiz_id, question_ids = await add_quiz(engine)
    await finish(client, await start(client, quiz_id), [3, 1, None])

    retry = await start(client, quiz_id, "wrong")

    assert retry["question_ids"] == [question_ids[0], question_ids[2]]
    assert retry["mode"] == "wrong"


async def test_repeat_of_repeat_uses_its_own_mistakes(client, engine):
    quiz_id, question_ids = await add_quiz(engine)
    await finish(client, await start(client, quiz_id), [3, 3, 2])
    await finish(client, await start(client, quiz_id, "wrong"), [0, 3])

    retry = await start(client, quiz_id, "wrong")

    assert retry["question_ids"] == [question_ids[1]]


@pytest.mark.parametrize("chosen", [None, [0, 1, 2]], ids=["no_finished_attempt", "no_mistakes"])
async def test_repeat_without_mistakes_is_rejected(client, engine, chosen):
    quiz_id, _ = await add_quiz(engine)
    if chosen is not None:
        await finish(client, await start(client, quiz_id), chosen)

    response = await client.post(f"/api/quizzes/{quiz_id}/attempts", json={"mode": "wrong"})

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "nothing_to_repeat"


async def test_quiz_list_shows_last_result(client, engine):
    quiz_id, question_ids = await add_quiz(engine)
    await add_quiz(engine)
    await finish(client, await start(client, quiz_id), [0, 3, 2])
    unfinished = await start(client, quiz_id)
    await answer(client, unfinished["id"], question_ids[0], 0)

    quizzes = {quiz["id"]: quiz for quiz in (await client.get("/api/quizzes")).json()}

    assert quizzes[quiz_id]["last_result"] == {"answered": 1, "correct": 1, "total": 3, "finished": False}
    assert [quiz["last_result"] for quiz in quizzes.values() if quiz["id"] != quiz_id] == [None]


async def test_finished_result_is_shown_in_list(client, engine):
    quiz_id, _ = await add_quiz(engine)
    await finish(client, await start(client, quiz_id), [0, 3, None])

    [quiz] = (await client.get("/api/quizzes")).json()

    assert quiz["last_result"] == {"answered": 3, "correct": 1, "total": 3, "finished": True}


async def test_deleting_quiz_removes_its_attempts(client, engine):
    quiz_id, question_ids = await add_quiz(engine)
    attempt = await start(client, quiz_id)
    await answer(client, attempt["id"], question_ids[0], 0)

    await client.delete(f"/api/quizzes/{quiz_id}")

    assert await count(engine, Attempt) == 0
    assert await count(engine, AttemptAnswer) == 0


async def test_attempt_list_is_empty_without_attempts(client, engine):
    await add_quiz(engine)

    response = await client.get("/api/attempts")

    assert response.status_code == 200
    assert response.json() == []


async def test_attempt_list_shows_newest_first_with_quiz_and_score(client, engine):
    quiz_id, question_ids = await add_quiz(engine)
    first = await start(client, quiz_id)
    await finish(client, first, [0, 3, None])
    retry = await start(client, quiz_id, "wrong")
    await answer(client, retry["id"], question_ids[1], 1)

    attempts = (await client.get("/api/attempts")).json()

    assert [(a["id"], a["mode"], a["answered"], a["correct"], a["total"]) for a in attempts] == [
        (retry["id"], "wrong", 1, 1, 2),
        (first["id"], "all", 3, 1, 3),
    ]
    assert attempts[0]["finished_at"] is None
    assert attempts[1]["finished_at"]
    assert attempts[1]["quiz"] == {"id": quiz_id, "title": "Fotosüntees", "topic": "Fotosüntees", "tags": []}


async def test_other_users_attempts_are_not_listed(client, engine):
    await add_user(engine, "bob")
    quiz_id, _ = await add_quiz(engine, username="bob")
    async with logged_in_client(app, "bob") as bob:
        await start(bob, quiz_id)

    assert (await client.get("/api/attempts")).json() == []


async def test_attempt_detail_has_questions_in_attempt_order_with_answers(client, engine):
    quiz_id, question_ids = await add_quiz(engine)
    await finish(client, await start(client, quiz_id), [3, 1, None])
    retry = await start(client, quiz_id, "wrong")
    await answer(client, retry["id"], question_ids[0], 0)

    response = await client.get(f"/api/attempts/{retry['id']}")

    assert response.status_code == 200
    detail = response.json()
    assert detail["mode"] == "wrong"
    assert [question["id"] for question in detail["questions"]] == [question_ids[0], question_ids[2]]
    assert detail["questions"][0]["explanations"] == ["a", "b", "c", "d"]
    assert detail["answers"] == [{"question_id": question_ids[0], "chosen_index": 0, "is_correct": True}]
    assert (detail["answered"], detail["correct"], detail["total"]) == (1, 1, 2)
    assert detail["quiz"]["id"] == quiz_id


async def test_unknown_attempt_detail_returns_404(client):
    response = await client.get("/api/attempts/999")

    assert response.status_code == 404
    assert response.json()["detail"] == {"code": "attempt_not_found", "params": {"attempt_id": 999}}


async def test_other_users_attempt_detail_is_not_found(client, engine):
    await add_user(engine, "bob")
    quiz_id, _ = await add_quiz(engine, username="bob")
    async with logged_in_client(app, "bob") as bob:
        attempt = await start(bob, quiz_id)

    response = await client.get(f"/api/attempts/{attempt['id']}")

    assert response.status_code == 404
