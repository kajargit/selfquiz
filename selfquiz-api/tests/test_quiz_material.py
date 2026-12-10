import base64
import io
from datetime import datetime
from pathlib import Path

import anthropic
import httpx2
import pytest
from httpx import AsyncClient
from pypdf import PdfReader

from app import materials
from app.claude import SYSTEM_PROMPT
from app.models import Quiz
from tests.support import add_user, client_for, logged_in_client, pdf_bytes, use_engine
from tests.test_quizzes import (
    REQUEST,
    FakeMessages,
    add_quiz,
    app,
    body,
    claude,
    client,
    count,
    question,
    quiz_json,
    response,
    text_block,
)

PDF = pdf_bytes(pages=3)

def material_body(material_id: int, topic: str | None = None) -> dict:
    payload = {**body(), "material_id": material_id}
    del payload["topic"]
    return payload if topic is None else {**payload, "topic": topic}


async def upload_pdf(client: AsyncClient, filename: str = "Konspekt.pdf") -> dict:
    result = await client.post("/api/materials", files={"file": (filename, PDF, "application/pdf")})
    assert result.status_code == 201, result.text
    return result.json()


async def paste_text(client: AsyncClient, text: str = "Klorofüll neelab valgust.") -> dict:
    result = await client.post("/api/materials/text", json={"name": "Märkmed", "text": text})
    assert result.status_code == 201, result.text
    return result.json()


def two_questions(claude: FakeMessages) -> None:
    claude.result = response(text_block(quiz_json(question(1), question(2))))


async def test_quiz_from_pdf_sends_document_and_saves_material(client, claude):
    material = await upload_pdf(client)
    two_questions(claude)

    result = await client.post("/api/quizzes", json=material_body(material["id"]))

    assert result.status_code == 201, result.text
    quiz = result.json()
    assert quiz["topic"] is None
    assert quiz["material"] == {"id": material["id"], "name": "Konspekt"}
    [call] = claude.calls
    document, request = call["messages"][0]["content"]
    assert document == {
        "type": "document",
        "source": {"type": "base64", "media_type": "application/pdf", "data": base64.b64encode(PDF).decode()},
        "title": "Konspekt",
    }
    assert request == {
        "type": "text",
        "text": 'Source material: the attached document "Konspekt"\nNumber of questions: 2\nDifficulty: intermediate',
    }


async def test_quiz_from_text_with_topic_sends_text_document(client, claude):
    material = await paste_text(client)
    two_questions(claude)

    result = await client.post("/api/quizzes", json=material_body(material["id"], topic="Valgus"))

    assert result.status_code == 201, result.text
    assert result.json()["topic"] == "Valgus"
    document, request = claude.calls[0]["messages"][0]["content"]
    assert document["source"] == {"type": "text", "media_type": "text/plain", "data": "Klorofüll neelab valgust."}
    assert document["title"] == "Märkmed"
    assert request["text"].startswith('Source material: the attached document "Märkmed"\nTopic: Valgus\n')


def test_system_prompt_keeps_questions_within_material():
    assert "only on that material" in SYSTEM_PROMPT
    assert "where in the material the answer is found" in SYSTEM_PROMPT


async def test_quiz_needs_topic_or_material(client, claude):
    payload = body()
    del payload["topic"]

    result = await client.post("/api/quizzes", json=payload)

    assert result.status_code == 422
    assert claude.calls == []


async def test_unknown_material_is_not_found(client, engine, claude):
    result = await client.post("/api/quizzes", json=material_body(999))

    assert result.status_code == 404
    assert result.json()["detail"] == {"code": "material_not_found", "params": {"material_id": 999}}
    assert claude.calls == []
    assert await count(engine, Quiz) == 0


async def test_other_users_material_is_not_used(client, engine, claude):
    await add_user(engine, "bob")
    async with logged_in_client(app, "bob") as bob:
        material = await upload_pdf(bob)

    result = await client.post("/api/quizzes", json=material_body(material["id"]))

    assert result.status_code == 404
    assert claude.calls == []


async def test_missing_material_file_is_reported(client, claude, files_dir: Path):
    material = await upload_pdf(client)
    for path in files_dir.rglob("*.pdf"):
        path.unlink()

    result = await client.post("/api/quizzes", json=material_body(material["id"]))

    assert (result.status_code, result.json()["detail"]["code"]) == (404, "material_file_missing")
    assert claude.calls == []


@pytest.mark.parametrize(
    "error",
    [
        anthropic.BadRequestError("too many pages", response=httpx2.Response(400, request=REQUEST), body=None),
        anthropic.ContentTooLargeError("too large", response=httpx2.Response(413, request=REQUEST), body=None),
    ],
)
async def test_material_rejected_by_claude_is_reported(client, engine, claude, error):
    material = await upload_pdf(client)
    claude.result = error

    result = await client.post("/api/quizzes", json=material_body(material["id"]))

    assert result.status_code == 422
    assert result.json()["detail"]["code"] == "claude_material_rejected"
    assert await count(engine, Quiz) == 0


async def test_bad_request_without_material_stays_claude_failed(client, claude):
    claude.result = anthropic.BadRequestError("bad", response=httpx2.Response(400, request=REQUEST), body=None)

    result = await client.post("/api/quizzes", json=body())

    assert (result.status_code, result.json()["detail"]["code"]) == (502, "claude_failed")


async def test_deleting_material_keeps_quiz(client, engine, claude):
    material = await upload_pdf(client)
    two_questions(claude)
    quiz = (await client.post("/api/quizzes", json=material_body(material["id"], topic="Valgus"))).json()

    assert (await client.delete(f"/api/materials/{material['id']}")).status_code == 204

    kept = (await client.get(f"/api/quizzes/{quiz['id']}")).json()
    assert kept["material"] is None
    assert kept["topic"] == "Valgus"
    assert [item["material"] for item in (await client.get("/api/quizzes")).json()] == [None]


async def test_quizzes_without_topic_are_not_in_topic_list(client, engine, claude):
    await add_quiz(engine, "Fotosüntees", datetime(2026, 12, 1, 10, 0))
    material = await upload_pdf(client)
    two_questions(claude)
    assert (await client.post("/api/quizzes", json=material_body(material["id"]))).status_code == 201

    assert (await client.get("/api/topics")).json() == ["Fotosüntees"]


async def test_attempt_list_accepts_quiz_without_topic(client, claude):
    material = await upload_pdf(client)
    two_questions(claude)
    quiz = (await client.post("/api/quizzes", json=material_body(material["id"]))).json()
    assert (await client.post(f"/api/quizzes/{quiz['id']}/attempts", json={"mode": "all"})).status_code == 201

    attempts = await client.get("/api/attempts")

    assert attempts.status_code == 200
    assert attempts.json()[0]["quiz"]["topic"] is None


def estimate_body(**extra) -> dict:
    payload = {key: value for key, value in body().items() if key != "title"}
    return {**payload, **extra}


def attached_pages(call: dict) -> int:
    document = call["messages"][0]["content"][0]
    return len(PdfReader(io.BytesIO(base64.b64decode(document["source"]["data"]))).pages)


async def test_estimate_for_topic_quiz_counts_the_same_request(client, claude):
    claude.count_result = 2000

    result = await client.post("/api/quizzes/estimate", json=estimate_body(question_count=10))

    assert result.status_code == 200, result.text
    estimate = result.json()
    assert estimate == {
        "input_tokens": 2000,
        "output_tokens_min": 3500,
        "output_tokens_max": 14000,
        "context_window": 1_000_000,
        "fits": True,
        "cost_min_usd": pytest.approx((2000 * 4 + 3500 * 20) / 1_000_000),
        "cost_max_usd": pytest.approx((2000 * 4 + 14000 * 20) / 1_000_000),
        "prices_checked": "2026-12-10",
    }
    [call] = claude.count_calls
    assert set(call) == {"model", "system", "thinking", "output_config", "messages"}
    assert call["messages"][0]["content"].startswith("Topic: Fotosüntees\nNumber of questions: 10")
    assert claude.calls == []


async def test_output_estimate_is_capped_at_max_tokens(client, claude):
    result = await client.post("/api/quizzes/estimate", json=estimate_body(question_count=20))
    assert result.json()["output_tokens_max"] == 16000


async def test_context_window_is_read_once_from_models_api(client, claude):
    await client.post("/api/quizzes/estimate", json=estimate_body())
    claude.context_window = 5
    result = await client.post("/api/quizzes/estimate", json=estimate_body())
    assert result.json()["context_window"] == 1_000_000


async def test_page_range_sends_only_selected_pages(client, claude):
    material = (await client.post("/api/materials", files={"file": ("Raamat.pdf", pdf_bytes(pages=5), "application/pdf")})).json()
    two_questions(claude)

    result = await client.post("/api/quizzes", json={**material_body(material["id"]), "page_from": 2, "page_to": 3})

    assert result.status_code == 201, result.text
    [count_call] = claude.count_calls
    [call] = claude.calls
    assert attached_pages(count_call) == attached_pages(call) == 2
    request = call["messages"][0]["content"][1]["text"]
    assert request.startswith('Source material: the attached document "Raamat", pages 2–3 of the original.')
    assert "Page 1 of the attachment is page 2 of the original" in request


async def test_full_page_range_sends_whole_file_without_page_note(client, claude):
    material = await upload_pdf(client)
    two_questions(claude)

    await client.post("/api/quizzes", json={**material_body(material["id"]), "page_from": 1, "page_to": 3})

    [call] = claude.calls
    assert call["messages"][0]["content"][0]["source"]["data"] == base64.b64encode(PDF).decode()
    assert "pages" not in call["messages"][0]["content"][1]["text"]


@pytest.mark.parametrize(("page_from", "page_to"), [(4, None), (2, 1), (1, 4)])
async def test_invalid_page_range_is_rejected(client, claude, page_from, page_to):
    material = await upload_pdf(client)

    result = await client.post(
        "/api/quizzes/estimate", json=estimate_body(material_id=material["id"], page_from=page_from, page_to=page_to)
    )

    assert result.status_code == 422
    assert result.json()["detail"] == {"code": "material_page_range_invalid", "params": {"page_count": 3}}
    assert claude.count_calls == []


async def test_too_many_pages_are_rejected_before_counting(client, claude, monkeypatch):
    monkeypatch.setattr(materials, "MAX_PDF_PAGES", 2)
    material = await upload_pdf(client)

    result = await client.post("/api/quizzes", json=material_body(material["id"]))

    assert result.status_code == 422
    assert result.json()["detail"] == {
        "code": "material_too_many_pages",
        "params": {"pages": 3, "max_pages": 2, "page_count": 3},
    }
    assert (claude.count_calls, claude.calls) == ([], [])


async def test_pages_for_text_material_are_rejected(client, claude):
    material = await paste_text(client)

    result = await client.post("/api/quizzes/estimate", json=estimate_body(material_id=material["id"], page_from=1))

    assert (result.status_code, result.json()["detail"]["code"]) == (422, "material_pages_not_pdf")


async def test_pages_without_material_are_rejected(client, claude):
    result = await client.post("/api/quizzes/estimate", json=estimate_body(page_from=1))
    assert result.status_code == 422
    assert claude.count_calls == []


@pytest.mark.parametrize("page", [0, -1])
async def test_page_numbers_start_from_one(client, claude, page):
    material = await upload_pdf(client)
    result = await client.post("/api/quizzes/estimate", json=estimate_body(material_id=material["id"], page_from=page))
    assert result.status_code == 422


async def test_material_that_does_not_fit_is_not_generated(client, engine, claude):
    material = await upload_pdf(client)
    claude.count_result = 996_000

    estimate = (await client.post("/api/quizzes/estimate", json=estimate_body(material_id=material["id"]))).json()
    result = await client.post("/api/quizzes", json=material_body(material["id"]))

    assert estimate["fits"] is False
    assert result.status_code == 422
    assert result.json()["detail"] == {
        "code": "material_too_long",
        "params": {"input_tokens": 996_000, "context_window": 1_000_000},
    }
    assert claude.calls == []
    assert await count(engine, Quiz) == 0


async def test_topic_quiz_is_not_counted_before_generation(client, claude):
    two_questions(claude)
    assert (await client.post("/api/quizzes", json=body())).status_code == 201
    assert claude.count_calls == []


async def test_rejection_reason_from_claude_is_returned(client, claude):
    material = await upload_pdf(client)
    claude.count_result = anthropic.BadRequestError(
        "prompt is too long", response=httpx2.Response(400, request=REQUEST), body=None
    )

    result = await client.post("/api/quizzes/estimate", json=estimate_body(material_id=material["id"]))

    assert result.status_code == 422
    assert result.json()["detail"] == {
        "code": "claude_material_rejected",
        "params": {"reason": "prompt is too long"},
    }


async def test_estimate_requires_login(engine):
    use_engine(app, engine)
    async with client_for(app) as anonymous:
        result = await anonymous.post("/api/quizzes/estimate", json=estimate_body())
    app.dependency_overrides.clear()
    assert result.status_code == 401
