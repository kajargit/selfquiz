import json
from collections.abc import AsyncIterator
from datetime import datetime
from types import SimpleNamespace
from typing import Any

import anthropic
import httpx2
import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app import claude as claude_module
from app.api_keys import anthropic_client
from app.claude import FALLBACK_BETA, MODEL, GeneratedQuestion
from app.main import app
from app.models import Base, Question, Quiz, Tag, User
from app.quizzes import shuffled
from tests.support import TEST_USERNAME, add_user, client_for, logged_in_client, use_engine

REQUEST = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


def question(number: int, correct_index: int = 1) -> dict[str, Any]:
    return {
        "text": f"Küsimus {number}?",
        "options": ["A", "B", "C", "D"],
        "correct_index": correct_index,
        "explanations": [f"Selgitus {number}{option}" for option in "ABCD"],
    }


def text_block(text: str) -> SimpleNamespace:
    return SimpleNamespace(type="text", text=text)


def quiz_json(*questions: dict[str, Any]) -> str:
    return json.dumps({"questions": list(questions)})


def response(
    *content: SimpleNamespace, stop_reason: str = "end_turn", model: str = MODEL
) -> SimpleNamespace:
    return SimpleNamespace(content=list(content), stop_reason=stop_reason, model=model)


class FakeMessages:
    def __init__(self) -> None:
        self.result: SimpleNamespace | Exception = response(text_block(quiz_json(question(1))))
        self.calls: list[dict[str, Any]] = []
        self.count_calls: list[dict[str, Any]] = []
        self.count_result: int | Exception = 1000
        self.context_window = 1_000_000

    async def create(self, **kwargs: Any) -> SimpleNamespace:
        self.calls.append(kwargs)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result

    async def count_tokens(self, **kwargs: Any) -> SimpleNamespace:
        self.count_calls.append(kwargs)
        if isinstance(self.count_result, Exception):
            raise self.count_result
        return SimpleNamespace(input_tokens=self.count_result)

    async def retrieve_model(self, model_id: str) -> SimpleNamespace:
        return SimpleNamespace(id=model_id, max_input_tokens=self.context_window)


def fake_client(claude: FakeMessages) -> SimpleNamespace:
    return SimpleNamespace(
        beta=SimpleNamespace(messages=claude), models=SimpleNamespace(retrieve=claude.retrieve_model)
    )


@pytest.fixture
def claude() -> FakeMessages:
    return FakeMessages()


@pytest.fixture
async def client(engine, claude) -> AsyncIterator[AsyncClient]:
    use_engine(app, engine)
    claude_module.context_windows.clear()
    app.dependency_overrides[anthropic_client] = lambda: fake_client(claude)
    async with logged_in_client(app) as client:
        yield client
    app.dependency_overrides.clear()


async def test_quiz_endpoints_require_login(engine):
    use_engine(app, engine)
    async with client_for(app) as anonymous:
        responses = [
            await anonymous.get("/api/quizzes"),
            await anonymous.post("/api/quizzes", json=body()),
            await anonymous.get("/api/tags"),
            await anonymous.get("/api/topics"),
        ]
    app.dependency_overrides.clear()
    assert [response.status_code for response in responses] == [401, 401, 401, 401]


async def count(engine: AsyncEngine, model: type[Base]) -> int:
    async with AsyncSession(engine) as session:
        return await session.scalar(select(func.count()).select_from(model))


def body(
    topic: str = "Fotosüntees",
    question_count: int = 2,
    language: str = "et",
    title: str = "Fotosüntees 1",
    **extra: Any,
) -> dict[str, Any]:
    return {"title": title, "topic": topic, "question_count": question_count, "language": language, **extra}


async def test_quiz_is_generated_and_saved(client, engine, claude):
    claude.result = response(text_block(quiz_json(question(1, correct_index=0), question(2, correct_index=3))))

    result = await client.post("/api/quizzes", json=body(topic="  Fotosüntees  ", title="  Taimed 1  "))

    assert result.status_code == 201
    quiz = result.json()
    assert quiz["title"] == "Taimed 1"
    assert quiz["topic"] == "Fotosüntees"
    assert quiz["language"] == "et"
    assert quiz["question_count"] == 2
    assert quiz["difficulty"] == "intermediate"
    assert quiz["instructions"] is None
    assert quiz["model"] == MODEL
    assert quiz["created_at"]
    assert quiz["tags"] == []
    assert [(q["position"], q["text"]) for q in quiz["questions"]] == [(1, "Küsimus 1?"), (2, "Küsimus 2?")]
    first, second = quiz["questions"]
    assert first["options"][first["correct_index"]] == "A"
    assert second["options"][second["correct_index"]] == "D"
    for number, saved in enumerate(quiz["questions"], start=1):
        assert sorted(saved["options"]) == ["A", "B", "C", "D"]
        assert saved["explanations"] == [f"Selgitus {number}{option}" for option in saved["options"]]
    assert await count(engine, Quiz) == 1
    assert await count(engine, Question) == 2


async def test_request_uses_agreed_model_settings(client, claude):
    claude.result = response(text_block(quiz_json(question(1), question(2))))

    await client.post("/api/quizzes", json=body())

    [call] = claude.calls
    assert call["model"] == MODEL
    assert call["thinking"] == {"type": "adaptive"}
    assert call["output_config"]["effort"] == "high"
    assert call["output_config"]["format"]["type"] == "json_schema"
    assert call["fallbacks"] == "default"
    assert call["betas"] == [FALLBACK_BETA]
    assert "Estonian" in call["system"]
    assert call["messages"] == [
        {"role": "user", "content": "Topic: Fotosüntees\nNumber of questions: 2\nDifficulty: intermediate"}
    ]


async def test_difficulty_and_instructions_are_sent_and_saved(client, claude):
    claude.result = response(text_block(quiz_json(question(1), question(2))))

    result = await client.post(
        "/api/quizzes", json=body(difficulty="expert", instructions="  Keskendu valgusreaktsioonidele  ")
    )

    assert result.status_code == 201
    assert result.json()["difficulty"] == "expert"
    assert result.json()["instructions"] == "Keskendu valgusreaktsioonidele"
    [call] = claude.calls
    assert call["messages"][0]["content"].endswith(
        "Difficulty: expert\nInstructions: Keskendu valgusreaktsioonidele"
    )


async def test_blank_instructions_are_not_sent_or_saved(client, claude):
    claude.result = response(text_block(quiz_json(question(1), question(2))))

    result = await client.post("/api/quizzes", json=body(instructions="   "))

    assert result.status_code == 201
    assert result.json()["instructions"] is None
    assert "Instructions" not in claude.calls[0]["messages"][0]["content"]


def test_shuffle_moves_options_explanations_and_correct_index_together():
    original = GeneratedQuestion(
        text="K?", options=["A", "B", "C", "D"], correct_index=1, explanations=["eA", "eB", "eC", "eD"]
    )

    result = shuffled(original, [3, 1, 0, 2])

    assert result.options == ["D", "B", "A", "C"]
    assert result.explanations == ["eD", "eB", "eA", "eC"]
    assert result.correct_index == 1
    assert shuffled(original, [1, 0, 2, 3]).correct_index == 0


async def test_model_that_answered_is_saved(client, engine, claude):
    claude.result = response(
        text_block('{"questions": ['),
        SimpleNamespace(type="fallback"),
        text_block(quiz_json(question(1), question(2))),
        model="claude-opus-4-8",
    )

    result = await client.post("/api/quizzes", json=body())

    assert result.status_code == 201
    assert result.json()["model"] == "claude-opus-4-8"


@pytest.mark.parametrize(
    "payload",
    [
        body(topic=""),
        body(topic="   "),
        body(topic="x" * 201),
        body(title=""),
        body(title="   "),
        body(title="x" * 201),
        {"topic": "Fotosüntees", "question_count": 2, "language": "et"},
        body(question_count=0),
        body(question_count=21),
        body(language="de"),
        body(difficulty="hard"),
        body(difficulty=None),
        body(instructions="x" * 501),
    ],
)
async def test_invalid_request_is_rejected_without_calling_claude(client, engine, claude, payload):
    result = await client.post("/api/quizzes", json=payload)

    assert result.status_code == 422
    assert claude.calls == []
    assert await count(engine, Quiz) == 0


@pytest.mark.parametrize(
    "error, status, code",
    [
        (anthropic.RateLimitError("limit", response=httpx2.Response(429, request=REQUEST), body=None), 429, "claude_rate_limited"),
        (anthropic.APIConnectionError(request=REQUEST), 503, "claude_unreachable"),
        (anthropic.APITimeoutError(request=REQUEST), 503, "claude_unreachable"),
        (anthropic.InternalServerError("boom", response=httpx2.Response(500, request=REQUEST), body=None), 502, "claude_failed"),
    ],
)
async def test_api_error_is_reported_and_nothing_is_saved(client, engine, claude, error, status, code):
    claude.result = error

    result = await client.post("/api/quizzes", json=body())

    assert result.status_code == status
    assert result.json() == {"detail": {"code": code, "params": {}}}
    assert await count(engine, Quiz) == 0


async def test_refusal_is_reported_and_nothing_is_saved(client, engine, claude):
    claude.result = response(stop_reason="refusal")

    result = await client.post("/api/quizzes", json=body())

    assert result.status_code == 422
    assert result.json()["detail"]["code"] == "claude_refused"
    assert await count(engine, Quiz) == 0


def with_options(options: list[str]) -> dict[str, Any]:
    return {**question(2), "options": options}


@pytest.mark.parametrize(
    "reply",
    [
        response(text_block(quiz_json(question(1), question(2))), stop_reason="max_tokens"),
        response(text_block("not json")),
        response(text_block('{"questions": [{"text": "x"}]}')),
        response(),
        response(text_block(quiz_json(question(1)))),
        response(text_block(quiz_json(question(1), question(2), question(3)))),
        response(text_block(quiz_json(question(1), with_options(["A", "B", "C"])))),
        response(text_block(quiz_json(question(1), with_options(["A", "B", "C", "D", "E"])))),
        response(text_block(quiz_json(question(1), with_options(["A", "B", " ", "D"])))),
        response(text_block(quiz_json(question(1), question(2, correct_index=4)))),
        response(text_block(quiz_json(question(1), question(2, correct_index=-1)))),
        response(text_block(quiz_json(question(1), {**question(2), "text": " "}))),
        response(text_block(quiz_json(question(1), {**question(2), "explanations": ["a", "b", " ", "d"]}))),
        response(text_block(quiz_json(question(1), {**question(2), "explanations": ["a", "b", "c"]}))),
    ],
    ids=[
        "truncated",
        "not_json",
        "missing_fields",
        "no_text",
        "too_few_questions",
        "too_many_questions",
        "three_options",
        "five_options",
        "blank_option",
        "index_too_high",
        "index_negative",
        "blank_question",
        "blank_explanation",
        "three_explanations",
    ],
)
async def test_invalid_output_is_rejected_and_nothing_is_saved(client, engine, claude, reply):
    claude.result = reply

    result = await client.post("/api/quizzes", json=body())

    assert result.status_code == 502
    assert result.json()["detail"]["code"] == "claude_invalid_output"
    assert await count(engine, Quiz) == 0


async def add_quiz(
    engine: AsyncEngine,
    topic: str,
    created_at: datetime,
    positions: tuple[int, ...] = (1,),
    tags: tuple[str, ...] = (),
    username: str = TEST_USERNAME,
    title: str | None = None,
) -> int:
    async with AsyncSession(engine) as session:
        user_id = await session.scalar(select(User.id).where(User.username == username))
        existing = {tag.key: tag for tag in await session.scalars(select(Tag).where(Tag.user_id == user_id))}
        quiz = Quiz(
            user_id=user_id,
            title=title or topic,
            topic=topic,
            language="et",
            question_count=len(positions),
            difficulty="intermediate",
            model=MODEL,
            created_at=created_at,
            tags=[existing.get(name.casefold()) or Tag(user_id=user_id, name=name, key=name.casefold()) for name in tags],
            questions=[
                Question(
                    position=position,
                    text=f"Küsimus {position}?",
                    options=["A", "B", "C", "D"],
                    correct_index=0,
                    explanations=["Selgitus A", "Selgitus B", "Selgitus C", "Selgitus D"],
                )
                for position in positions
            ],
        )
        session.add(quiz)
        await session.flush()
        quiz_id = quiz.id
        await session.commit()
        return quiz_id


async def test_empty_list(client):
    result = await client.get("/api/quizzes")

    assert result.status_code == 200
    assert result.json() == []


async def test_list_shows_newest_first_without_questions(client, engine):
    await add_quiz(engine, "Vana", datetime(2026, 12, 1, 10, 0))
    await add_quiz(engine, "Uus", datetime(2026, 12, 8, 10, 0))
    await add_quiz(engine, "Keskmine", datetime(2026, 12, 5, 10, 0))

    result = await client.get("/api/quizzes")

    assert result.status_code == 200
    quizzes = result.json()
    assert [quiz["topic"] for quiz in quizzes] == ["Uus", "Keskmine", "Vana"]
    assert set(quizzes[0]) == {
        "id", "title", "topic", "material", "language", "question_count", "difficulty", "model", "created_at",
        "tags", "last_result",
    }


async def test_quizzes_created_at_same_time_show_later_first(client, engine):
    same_time = datetime(2026, 12, 8, 10, 0)
    await add_quiz(engine, "Esimene", same_time)
    await add_quiz(engine, "Teine", same_time)

    result = await client.get("/api/quizzes")

    assert [quiz["topic"] for quiz in result.json()] == ["Teine", "Esimene"]


async def test_quiz_is_returned_with_questions_in_order(client, engine):
    quiz_id = await add_quiz(engine, "Fotosüntees", datetime(2026, 12, 8, 10, 0), positions=(3, 1, 2))

    result = await client.get(f"/api/quizzes/{quiz_id}")

    assert result.status_code == 200
    quiz = result.json()
    assert quiz["id"] == quiz_id
    assert quiz["topic"] == "Fotosüntees"
    assert [question["position"] for question in quiz["questions"]] == [1, 2, 3]
    assert quiz["questions"][0] == {
        "id": quiz["questions"][0]["id"],
        "position": 1,
        "text": "Küsimus 1?",
        "options": ["A", "B", "C", "D"],
        "correct_index": 0,
        "explanations": ["Selgitus A", "Selgitus B", "Selgitus C", "Selgitus D"],
    }


async def test_created_quiz_can_be_read_back(client, claude):
    claude.result = response(text_block(quiz_json(question(1), question(2))))
    created = (await client.post("/api/quizzes", json=body())).json()

    result = await client.get(f"/api/quizzes/{created['id']}")

    assert result.status_code == 200
    assert result.json() == created


async def test_unknown_quiz_returns_404(client, engine):
    await add_quiz(engine, "Olemas", datetime(2026, 12, 8, 10, 0))

    result = await client.get("/api/quizzes/999")

    assert result.status_code == 404
    assert result.json() == {"detail": {"code": "quiz_not_found", "params": {"quiz_id": 999}}}


async def test_non_numeric_quiz_id_is_rejected(client):
    result = await client.get("/api/quizzes/abc")

    assert result.status_code == 422


async def test_deleted_quiz_and_its_questions_are_removed(client, engine):
    kept_id = await add_quiz(engine, "Jääb alles", datetime(2026, 12, 7, 10, 0), positions=(1, 2))
    deleted_id = await add_quiz(engine, "Kustutatav", datetime(2026, 12, 8, 10, 0), positions=(1, 2, 3))

    result = await client.delete(f"/api/quizzes/{deleted_id}")

    assert result.status_code == 204
    assert result.content == b""
    assert (await client.get(f"/api/quizzes/{deleted_id}")).status_code == 404
    assert [quiz["id"] for quiz in (await client.get("/api/quizzes")).json()] == [kept_id]
    assert await count(engine, Question) == 2


async def test_deleting_unknown_quiz_returns_404(client, engine):
    await add_quiz(engine, "Olemas", datetime(2026, 12, 8, 10, 0))

    result = await client.delete("/api/quizzes/999")

    assert result.status_code == 404
    assert result.json() == {"detail": {"code": "quiz_not_found", "params": {"quiz_id": 999}}}
    assert await count(engine, Quiz) == 1


async def test_deleting_quiz_twice_returns_404(client, engine):
    quiz_id = await add_quiz(engine, "Kustutatav", datetime(2026, 12, 8, 10, 0))

    assert (await client.delete(f"/api/quizzes/{quiz_id}")).status_code == 204
    assert (await client.delete(f"/api/quizzes/{quiz_id}")).status_code == 404


async def test_deleting_with_non_numeric_id_is_rejected(client):
    result = await client.delete("/api/quizzes/abc")

    assert result.status_code == 422


NOW = datetime(2026, 12, 8, 10, 0)


async def test_title_can_be_renamed_and_topic_stays(client, engine):
    quiz_id = await add_quiz(engine, "Fotosüntees", NOW, positions=(1, 2))

    result = await client.patch(f"/api/quizzes/{quiz_id}", json={"title": "  Bioloogia 1  "})

    assert result.status_code == 200
    quiz = result.json()
    assert (quiz["title"], quiz["topic"]) == ("Bioloogia 1", "Fotosüntees")
    assert [question["position"] for question in quiz["questions"]] == [1, 2]
    assert (await client.get(f"/api/quizzes/{quiz_id}")).json()["title"] == "Bioloogia 1"


async def test_tags_are_added_trimmed_deduplicated_and_sorted(client, engine):
    quiz_id = await add_quiz(engine, "Fotosüntees", NOW)

    result = await client.patch(
        f"/api/quizzes/{quiz_id}", json={"tags": [" Taimed ", "bioloogia", "Bioloogia", "Äri", "äri"]}
    )

    assert result.status_code == 200
    assert result.json()["tags"] == ["bioloogia", "Taimed", "Äri"]
    assert result.json()["topic"] == "Fotosüntees"
    assert await count(engine, Tag) == 3


async def test_tags_are_replaced_and_removed(client, engine):
    quiz_id = await add_quiz(engine, "Fotosüntees", NOW, tags=("bioloogia", "taimed"))

    replaced = await client.patch(f"/api/quizzes/{quiz_id}", json={"tags": ["keemia"]})
    removed = await client.patch(f"/api/quizzes/{quiz_id}", json={"tags": []})

    assert replaced.json()["tags"] == ["keemia"]
    assert removed.json()["tags"] == []
    assert (await client.get(f"/api/quizzes/{quiz_id}")).json()["tags"] == []


async def test_existing_tag_is_reused_with_its_original_spelling(client, engine):
    await add_quiz(engine, "Fotosüntees", NOW, tags=("Bioloogia",))
    other_id = await add_quiz(engine, "Rakk", NOW)

    result = await client.patch(f"/api/quizzes/{other_id}", json={"tags": ["BIOLOOGIA"]})

    assert result.json()["tags"] == ["Bioloogia"]
    assert await count(engine, Tag) == 1


async def test_tags_are_shown_in_quiz_list(client, engine):
    await add_quiz(engine, "Fotosüntees", NOW, tags=("taimed", "bioloogia"))

    result = await client.get("/api/quizzes")

    assert result.json()[0]["tags"] == ["bioloogia", "taimed"]


async def test_empty_update_changes_nothing(client, engine):
    quiz_id = await add_quiz(engine, "Fotosüntees", NOW, tags=("bioloogia",))

    result = await client.patch(f"/api/quizzes/{quiz_id}", json={})

    assert result.status_code == 200
    assert result.json()["topic"] == "Fotosüntees"
    assert result.json()["tags"] == ["bioloogia"]


@pytest.mark.parametrize(
    "payload",
    [
        {"title": ""},
        {"title": "   "},
        {"title": "x" * 201},
        {"title": None},
        {"topic": "Muu teema"},
        {"tags": None},
        {"tags": [""]},
        {"tags": ["  "]},
        {"tags": ["x" * 51]},
        {"tags": [f"silt{number}" for number in range(11)]},
        {"tags": "bioloogia"},
    ],
)
async def test_invalid_update_is_rejected(client, engine, payload):
    quiz_id = await add_quiz(engine, "Fotosüntees", NOW, tags=("bioloogia",))

    result = await client.patch(f"/api/quizzes/{quiz_id}", json=payload)

    assert result.status_code == 422
    quiz = (await client.get(f"/api/quizzes/{quiz_id}")).json()
    assert (quiz["title"], quiz["topic"], quiz["tags"]) == ("Fotosüntees", "Fotosüntees", ["bioloogia"])


async def test_ten_tags_are_allowed(client, engine):
    quiz_id = await add_quiz(engine, "Fotosüntees", NOW)

    result = await client.patch(f"/api/quizzes/{quiz_id}", json={"tags": [f"silt{number}" for number in range(10)]})

    assert result.status_code == 200
    assert len(result.json()["tags"]) == 10


async def test_updating_unknown_quiz_returns_404(client):
    result = await client.patch("/api/quizzes/999", json={"title": "Uus nimi"})

    assert result.status_code == 404
    assert result.json() == {"detail": {"code": "quiz_not_found", "params": {"quiz_id": 999}}}


async def test_tag_list_shows_only_used_tags_alphabetically(client, engine):
    await add_quiz(engine, "Fotosüntees", NOW, tags=("taimed", "Bioloogia"))
    unused_id = await add_quiz(engine, "Rakk", NOW, tags=("kasutamata",))
    await client.patch(f"/api/quizzes/{unused_id}", json={"tags": ["bioloogia"]})

    result = await client.get("/api/tags")

    assert result.status_code == 200
    assert result.json() == ["Bioloogia", "taimed"]


async def test_tag_list_is_empty_without_tags(client):
    result = await client.get("/api/tags")

    assert result.status_code == 200
    assert result.json() == []


async def test_deleting_quiz_keeps_its_tags_but_removes_links(client, engine):
    quiz_id = await add_quiz(engine, "Fotosüntees", NOW, tags=("bioloogia",))

    await client.delete(f"/api/quizzes/{quiz_id}")

    assert await count(engine, Tag) == 1
    assert (await client.get("/api/tags")).json() == []


async def test_created_quiz_belongs_to_logged_in_user(client, engine):
    await client.post("/api/quizzes", json=body(question_count=1))

    async with AsyncSession(engine) as session:
        owner = await session.scalar(select(User.username).join(Quiz, Quiz.user_id == User.id))
    assert owner == TEST_USERNAME


async def test_other_users_quizzes_are_not_listed(client, engine):
    await add_user(engine, "bob")
    await add_quiz(engine, "Minu test", NOW)
    await add_quiz(engine, "Võõras test", NOW, tags=("võõras",), username="bob")

    assert [quiz["topic"] for quiz in (await client.get("/api/quizzes")).json()] == ["Minu test"]
    assert (await client.get("/api/tags")).json() == []


async def test_other_users_quiz_cannot_be_read_changed_or_deleted(client, engine):
    await add_user(engine, "bob")
    foreign_id = await add_quiz(engine, "Võõras test", NOW, username="bob")
    not_found = {"detail": {"code": "quiz_not_found", "params": {"quiz_id": foreign_id}}}

    responses = [
        await client.get(f"/api/quizzes/{foreign_id}"),
        await client.patch(f"/api/quizzes/{foreign_id}", json={"title": "Üle võetud"}),
        await client.delete(f"/api/quizzes/{foreign_id}"),
    ]

    assert [(r.status_code, r.json()) for r in responses] == [(404, not_found)] * 3
    async with AsyncSession(engine) as session:
        assert await session.scalar(select(Quiz.title).where(Quiz.id == foreign_id)) == "Võõras test"


async def test_tags_with_same_name_are_separate_per_user(client, engine):
    await add_user(engine, "bob")
    await add_quiz(engine, "Võõras test", NOW, tags=("Bioloogia",), username="bob")
    quiz_id = await add_quiz(engine, "Minu test", NOW)

    result = await client.patch(f"/api/quizzes/{quiz_id}", json={"tags": ["bioloogia"]})

    assert result.json()["tags"] == ["bioloogia"]
    assert await count(engine, Tag) == 2


async def test_quiz_cannot_be_created_without_api_key(engine, claude):
    use_engine(app, engine)
    async with logged_in_client(app) as client:
        result = await client.post("/api/quizzes", json=body())
    app.dependency_overrides.clear()

    assert result.status_code == 409
    assert result.json() == {"detail": {"code": "api_key_missing", "params": {"provider": "anthropic"}}}
    assert claude.calls == []
    assert await count(engine, Quiz) == 0


async def test_quiz_can_be_generated_in_english(client, claude):
    claude.result = response(text_block(quiz_json(question(1), question(2))))

    result = await client.post("/api/quizzes", json=body(language="en"))

    assert result.status_code == 201
    assert result.json()["language"] == "en"
    [call] = claude.calls
    assert "English" in call["system"]
    assert "Estonian" not in call["system"]


async def test_topics_are_listed_once_newest_first(client, engine):
    await add_quiz(engine, "Fotosüntees", datetime(2026, 12, 1, 10, 0))
    await add_quiz(engine, "Kubernetes", datetime(2026, 12, 3, 10, 0))
    await add_quiz(engine, "Fotosüntees", datetime(2026, 12, 5, 10, 0), title="Fotosüntees 2")

    result = await client.get("/api/topics")

    assert result.status_code == 200
    assert result.json() == ["Fotosüntees", "Kubernetes"]


async def test_topic_list_is_empty_without_quizzes(client):
    assert (await client.get("/api/topics")).json() == []


async def test_other_users_topics_are_not_listed(client, engine):
    await add_user(engine, "bob")
    await add_quiz(engine, "Minu teema", NOW)
    await add_quiz(engine, "Võõras teema", NOW, username="bob")

    assert (await client.get("/api/topics")).json() == ["Minu teema"]
