from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, func, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import make_engine
from app.models import Attempt, AttemptAnswer, Base, Question, Quiz, Tag, User

API_DIR = Path(__file__).resolve().parent.parent


def database_url(tmp_path: Path) -> str:
    return f"sqlite+aiosqlite:///{(tmp_path / 'test.db').as_posix()}"


@pytest.fixture
def migrated_url(tmp_path, monkeypatch):
    url = database_url(tmp_path)
    monkeypatch.setenv("DATABASE_URL", url)
    command.upgrade(Config(str(API_DIR / "alembic.ini")), "head")
    return url


@pytest.fixture
async def migrated_engine(migrated_url):
    engine = make_engine(migrated_url)
    yield engine
    await engine.dispose()


@pytest.fixture
async def session(migrated_engine):
    async with AsyncSession(migrated_engine, expire_on_commit=False) as s:
        yield s


@pytest.fixture
async def user_id(session) -> int:
    return await add_user(session, "alice")


async def add_user(session: AsyncSession, username: str) -> int:
    user = User(username=username, password_hash="hash")
    session.add(user)
    await session.commit()
    return user.id


def quiz(
    user_id: int, topic: str = "Fotosüntees", title: str = "Fotosüntees 1", difficulty: str = "beginner"
) -> Quiz:
    return Quiz(
        user_id=user_id,
        title=title,
        topic=topic,
        language="et",
        question_count=1,
        difficulty=difficulty,
        model="claude-opus-5-5",
    )


def question(quiz_id: int, position: int = 1, correct_index: int = 0) -> Question:
    return Question(
        quiz_id=quiz_id,
        position=position,
        text="Mis on klorofülli ülesanne?",
        options=["a", "b", "c", "d"],
        correct_index=correct_index,
        explanations=["a", "b", "c", "d"],
    )


async def add_quiz(session: AsyncSession, user_id: int) -> Quiz:
    new_quiz = quiz(user_id)
    session.add(new_quiz)
    await session.commit()
    return new_quiz


async def count(session: AsyncSession, model: type[Base]) -> int:
    return await session.scalar(select(func.count()).select_from(model))


async def test_migration_creates_all_model_tables(migrated_engine):
    async with migrated_engine.connect() as connection:
        tables = await connection.run_sync(lambda sync: set(inspect(sync).get_table_names()))
    assert tables - {"alembic_version"} == set(Base.metadata.tables)


async def test_migration_matches_models(migrated_engine):
    async with migrated_engine.connect() as connection:
        diff = await connection.run_sync(
            lambda sync: compare_metadata(MigrationContext.configure(sync), Base.metadata)
        )
    assert diff == []


async def test_quiz_with_questions_is_saved(session, user_id):
    new_quiz = await add_quiz(session, user_id)
    session.add_all([question(new_quiz.id, 1), question(new_quiz.id, 2, correct_index=3)])
    await session.commit()

    saved = await session.get(Quiz, new_quiz.id)
    assert saved.created_at is not None
    assert await count(session, Question) == 2


@pytest.mark.parametrize("topic", ["", "   "])
async def test_blank_topic_is_rejected(session, user_id, topic):
    session.add(quiz(user_id, topic))
    with pytest.raises(IntegrityError):
        await session.commit()


@pytest.mark.parametrize("title", ["", "   "])
async def test_blank_title_is_rejected(session, user_id, title):
    session.add(quiz(user_id, title=title))
    with pytest.raises(IntegrityError):
        await session.commit()


async def test_unknown_difficulty_is_rejected(session, user_id):
    session.add(quiz(user_id, difficulty="hard"))
    with pytest.raises(IntegrityError):
        await session.commit()


@pytest.mark.parametrize("chosen_index, valid", [(None, True), (3, True), (4, False), (-1, False)])
async def test_answer_chosen_index_must_be_an_option_or_null(session, user_id, chosen_index, valid):
    new_quiz = quiz(user_id)
    new_quiz.questions = [question(0)]
    new_quiz.attempts = [Attempt(question_ids=[], answers=[])]
    session.add(new_quiz)
    await session.flush()
    new_quiz.attempts[0].answers.append(
        AttemptAnswer(question_id=new_quiz.questions[0].id, chosen_index=chosen_index, is_correct=False)
    )
    if valid:
        await session.commit()
    else:
        with pytest.raises(IntegrityError):
            await session.commit()


async def test_question_for_unknown_quiz_is_rejected(session):
    session.add(question(quiz_id=999))
    with pytest.raises(IntegrityError):
        await session.commit()


async def test_same_position_twice_in_quiz_is_rejected(session, user_id):
    new_quiz = await add_quiz(session, user_id)
    session.add_all([question(new_quiz.id, 1), question(new_quiz.id, 1)])
    with pytest.raises(IntegrityError):
        await session.commit()


@pytest.mark.parametrize("correct_index", [-1, 4])
async def test_correct_index_outside_options_is_rejected(session, user_id, correct_index):
    new_quiz = await add_quiz(session, user_id)
    session.add(question(new_quiz.id, correct_index=correct_index))
    with pytest.raises(IntegrityError):
        await session.commit()


async def test_deleting_quiz_removes_its_questions(session, user_id):
    new_quiz = await add_quiz(session, user_id)
    session.add(question(new_quiz.id))
    await session.commit()
    session.expunge_all()

    await session.delete(await session.get(Quiz, new_quiz.id))
    await session.commit()

    assert await count(session, Question) == 0


async def test_quiz_without_user_is_rejected(session):
    session.add(Quiz(title="Fotosüntees", topic="Fotosüntees", language="et", question_count=1, model="claude-opus-5-5"))
    with pytest.raises(IntegrityError):
        await session.commit()


async def test_deleting_user_removes_their_quizzes_and_tags(session, user_id):
    new_quiz = await add_quiz(session, user_id)
    session.add_all([question(new_quiz.id), Tag(user_id=user_id, name="bioloogia", key="bioloogia")])
    await session.commit()
    session.expunge_all()

    await session.delete(await session.get(User, user_id))
    await session.commit()

    assert (await count(session, Quiz), await count(session, Question), await count(session, Tag)) == (0, 0, 0)


async def test_same_tag_key_for_different_users_is_allowed(session, user_id):
    other_id = await add_user(session, "bob")
    session.add_all([
        Tag(user_id=user_id, name="Bioloogia", key="bioloogia"),
        Tag(user_id=other_id, name="bioloogia", key="bioloogia"),
    ])
    await session.commit()
    assert await count(session, Tag) == 2


async def test_same_tag_key_twice_is_rejected(session, user_id):
    session.add_all([
        Tag(user_id=user_id, name="Bioloogia", key="bioloogia"),
        Tag(user_id=user_id, name="bioloogia", key="bioloogia"),
    ])
    with pytest.raises(IntegrityError):
        await session.commit()


async def test_blank_tag_name_is_rejected(session, user_id):
    session.add(Tag(user_id=user_id, name="  ", key="  "))
    with pytest.raises(IntegrityError):
        await session.commit()


def test_ownership_migration_removes_existing_quizzes_and_tags(tmp_path, monkeypatch):
    url = database_url(tmp_path)
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(API_DIR / "alembic.ini"))
    command.upgrade(config, "0003")
    sync_url = url.replace("+aiosqlite", "")
    engine = create_engine(sync_url)
    with engine.begin() as connection:
        connection.execute(text(
            "INSERT INTO quizzes (id, topic, language, question_count, model) VALUES (1, 'Vana', 'et', 1, 'm')"
        ))
        connection.execute(text(
            "INSERT INTO questions (quiz_id, position, text, options, correct_index, explanation) "
            "VALUES (1, 1, 'K?', '[\"a\",\"b\",\"c\",\"d\"]', 0, 'S')"
        ))
        connection.execute(text("INSERT INTO tags (id, name, key) VALUES (1, 'vana', 'vana')"))
        connection.execute(text("INSERT INTO quiz_tags (quiz_id, tag_id) VALUES (1, 1)"))

    command.upgrade(config, "head")

    with engine.connect() as connection:
        counts = [
            connection.scalar(text(f"SELECT count(*) FROM {table}"))
            for table in ("quizzes", "questions", "tags", "quiz_tags")
        ]
    engine.dispose()
    assert counts == [0, 0, 0, 0]


def test_title_migration_uses_topic_as_title(tmp_path, monkeypatch):
    url = database_url(tmp_path)
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(API_DIR / "alembic.ini"))
    command.upgrade(config, "0005")
    engine = create_engine(url.replace("+aiosqlite", ""))
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO users (id, username, password_hash) VALUES (1, 'alice', 'hash')"))
        connection.execute(text(
            "INSERT INTO quizzes (id, user_id, topic, language, question_count, model) "
            "VALUES (1, 1, 'Fotosüntees', 'et', 1, 'm')"
        ))

    command.upgrade(config, "0006")

    with engine.connect() as connection:
        title = connection.scalar(text("SELECT title FROM quizzes WHERE id = 1"))
    engine.dispose()
    assert title == "Fotosüntees"


def test_quality_migration_removes_existing_quizzes_but_keeps_tags(tmp_path, monkeypatch):
    url = database_url(tmp_path)
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(API_DIR / "alembic.ini"))
    command.upgrade(config, "0006")
    engine = create_engine(url.replace("+aiosqlite", ""))
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO users (id, username, password_hash) VALUES (1, 'alice', 'hash')"))
        connection.execute(text(
            "INSERT INTO quizzes (id, user_id, title, topic, language, question_count, model) "
            "VALUES (1, 1, 'Vana', 'Vana', 'et', 1, 'm')"
        ))
        connection.execute(text(
            "INSERT INTO questions (quiz_id, position, text, options, correct_index, explanation) "
            "VALUES (1, 1, 'K?', '[\"a\",\"b\",\"c\",\"d\"]', 0, 'S')"
        ))
        connection.execute(text("INSERT INTO tags (id, user_id, name, key) VALUES (1, 1, 'vana', 'vana')"))
        connection.execute(text("INSERT INTO quiz_tags (quiz_id, tag_id) VALUES (1, 1)"))

    command.upgrade(config, "head")

    with engine.connect() as connection:
        counts = [
            connection.scalar(text(f"SELECT count(*) FROM {table}"))
            for table in ("quizzes", "questions", "quiz_tags", "tags")
        ]
    engine.dispose()
    assert counts == [0, 0, 0, 1]


def seed_quiz_at_0010(connection) -> None:
    connection.execute(text("INSERT INTO users (id, username, password_hash) VALUES (1, 'alice', 'hash')"))
    connection.execute(text(
        "INSERT INTO quizzes (id, user_id, title, topic, language, question_count, difficulty, model) "
        "VALUES (1, 1, 'Vana', 'Vana', 'et', 1, 'beginner', 'm')"
    ))
    connection.execute(text(
        "INSERT INTO questions (id, quiz_id, position, text, options, correct_index, explanations) "
        "VALUES (1, 1, 1, 'K?', '[\"a\",\"b\",\"c\",\"d\"]', 0, '[\"a\",\"b\",\"c\",\"d\"]')"
    ))
    connection.execute(text("INSERT INTO tags (id, user_id, name, key) VALUES (1, 1, 'vana', 'vana')"))
    connection.execute(text("INSERT INTO quiz_tags (quiz_id, tag_id) VALUES (1, 1)"))
    connection.execute(text("INSERT INTO attempts (id, quiz_id, question_ids, mode) VALUES (1, 1, '[1]', 'all')"))
    connection.execute(text(
        "INSERT INTO attempt_answers (attempt_id, question_id, chosen_index, is_correct) VALUES (1, 1, 0, 1)"
    ))


def test_migrations_keep_rows_that_reference_rebuilt_tables(tmp_path, monkeypatch):
    url = database_url(tmp_path)
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(API_DIR / "alembic.ini"))
    command.upgrade(config, "0010")
    engine = create_engine(url.replace("+aiosqlite", ""))
    with engine.begin() as connection:
        seed_quiz_at_0010(connection)

    command.upgrade(config, "head")

    with engine.connect() as connection:
        counts = [
            connection.scalar(text(f"SELECT count(*) FROM {table}"))
            for table in ("quizzes", "questions", "quiz_tags", "tags", "attempts", "attempt_answers")
        ]
    engine.dispose()
    assert counts == [1, 1, 1, 1, 1, 1]


def test_migration_fails_on_foreign_key_violation(tmp_path, monkeypatch):
    url = database_url(tmp_path)
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(API_DIR / "alembic.ini"))
    command.upgrade(config, "0010")
    engine = create_engine(url.replace("+aiosqlite", ""))
    with engine.begin() as connection:
        seed_quiz_at_0010(connection)
        connection.execute(text("INSERT INTO quiz_tags (quiz_id, tag_id) VALUES (1, 99)"))

    with pytest.raises(RuntimeError, match="Foreign key violations"):
        command.upgrade(config, "head")
    with pytest.raises(RuntimeError, match="Foreign key violations"):
        command.upgrade(config, "head")
    engine.dispose()
