from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from fastapi import HTTPException
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app import materials
from app.main import app
from app.models import Material
from tests.support import add_user, client_for, logged_in_client, pdf_bytes, use_engine

PDF = pdf_bytes(pages=3)
MARKDOWN = "# Fotosüntees\n\nKlorofüll neelab valgust.".encode("utf-8")


@pytest.fixture
async def client(engine) -> AsyncIterator[AsyncClient]:
    use_engine(app, engine)
    async with logged_in_client(app) as client:
        yield client
    app.dependency_overrides.clear()


@pytest.fixture
async def other_client(engine, client) -> AsyncIterator[AsyncClient]:
    await add_user(engine, "bob")
    async with logged_in_client(app, "bob") as other:
        yield other


async def upload(client: AsyncClient, filename: str = "Konspekt.pdf", content: bytes = PDF, **data: str):
    return await client.post(
        "/api/materials", files={"file": (filename, content, "application/octet-stream")}, data=data
    )


async def uploaded(client: AsyncClient, **kwargs) -> dict:
    response = await upload(client, **kwargs)
    assert response.status_code == 201, response.text
    return response.json()


async def pasted(client: AsyncClient, name: str = "Märkmed", text: str = "Klorofüll neelab valgust.") -> dict:
    response = await client.post("/api/materials/text", json={"name": name, "text": text})
    assert response.status_code == 201, response.text
    return response.json()


def stored_files(files_dir: Path) -> list[Path]:
    return [path for path in files_dir.rglob("*") if path.is_file()]


def error_code(response) -> str:
    return response.json()["detail"]["code"]


async def count(engine: AsyncEngine) -> int:
    async with AsyncSession(engine) as session:
        return await session.scalar(select(func.count()).select_from(Material))


async def test_material_endpoints_require_login(engine):
    use_engine(app, engine)
    async with client_for(app) as anonymous:
        responses = [
            await anonymous.get("/api/materials"),
            await upload(anonymous),
            await anonymous.post("/api/materials/text", json={"name": "a", "text": "b"}),
            await anonymous.get("/api/materials/1/file"),
            await anonymous.patch("/api/materials/1", json={"name": "a"}),
            await anonymous.delete("/api/materials/1"),
        ]
    app.dependency_overrides.clear()
    assert [response.status_code for response in responses] == [401] * 6


async def test_uploaded_pdf_is_saved_listed_and_served(client, files_dir):
    material = await uploaded(client)

    assert {key: value for key, value in material.items() if key not in ("id", "created_at")} == {
        "name": "Konspekt",
        "original_filename": "Konspekt.pdf",
        "media_type": "application/pdf",
        "size_bytes": len(PDF),
        "page_count": 3,
    }
    [stored] = stored_files(files_dir)
    assert stored.read_bytes() == PDF
    assert stored.parent.name == "1"
    assert stored.name != "Konspekt.pdf"
    assert (await client.get("/api/materials")).json() == [material]
    served = await client.get(f"/api/materials/{material['id']}/file")
    assert served.status_code == 200
    assert served.content == PDF
    assert served.headers["content-type"] == "application/pdf"
    assert served.headers["content-disposition"].startswith("inline")


async def test_download_is_served_as_attachment(client):
    material = await uploaded(client)
    served = await client.get(f"/api/materials/{material['id']}/file", params={"download": "true"})
    assert served.headers["content-disposition"].startswith("attachment")


async def test_markdown_upload_with_own_name(client):
    material = await uploaded(client, filename="peatukk.MD", content=MARKDOWN, name="  3. peatükk  ")
    assert (material["name"], material["media_type"], material["page_count"]) == (
        "3. peatükk",
        "text/markdown; charset=utf-8",
        None,
    )


async def test_pasted_text_is_saved_as_text_file(client, files_dir):
    material = await pasted(client, text="  Klorofüll neelab valgust.  ")

    assert (material["name"], material["original_filename"], material["media_type"]) == (
        "Märkmed",
        None,
        "text/plain; charset=utf-8",
    )
    [stored] = stored_files(files_dir)
    assert stored.suffix == ".txt"
    assert stored.read_text(encoding="utf-8") == "Klorofüll neelab valgust."
    served = await client.get(f"/api/materials/{material['id']}/file", params={"download": "true"})
    assert "M%C3%A4rkmed.txt" in served.headers["content-disposition"]


async def test_materials_are_listed_newest_first(client):
    first = await pasted(client, name="Esimene")
    second = await pasted(client, name="Teine")
    assert [item["id"] for item in (await client.get("/api/materials")).json()] == [second["id"], first["id"]]


@pytest.mark.parametrize(
    ("filename", "content", "code"),
    [
        ("konspekt.docx", PDF, "material_file_type_unsupported"),
        ("konspekt", PDF, "material_file_type_unsupported"),
        ("konspekt.pdf", b"not a pdf", "material_invalid_file"),
        ("konspekt.pdf", b"%PDF-1.7\nkatki", "material_invalid_file"),
        ("konspekt.pdf", pdf_bytes(pages=0), "material_invalid_file"),
        ("konspekt.pdf", pdf_bytes(password=""), "material_pdf_encrypted"),
        ("konspekt.pdf", pdf_bytes(password="salajane"), "material_pdf_encrypted"),
        ("konspekt.txt", b"\xff\xfe\x00", "material_invalid_file"),
        ("konspekt.txt", b"  \n ", "material_invalid_file"),
        (".pdf", PDF, "material_file_type_unsupported"),
        ("  .pdf", PDF, "material_invalid_file"),
    ],
)
async def test_invalid_upload_is_rejected(client, files_dir, filename, content, code):
    response = await upload(client, filename=filename, content=content)
    assert response.status_code == 422
    assert error_code(response) == code
    assert stored_files(files_dir) == []


@pytest.mark.parametrize("filename", ["a\x01.pdf", "kaust/a.pdf", "kaust\\a.pdf", "a" * 252 + ".pdf"])
def test_unsafe_filename_is_rejected(filename):
    with pytest.raises(HTTPException) as error:
        materials.check_filename(filename)
    assert error.value.detail["code"] == "material_invalid_file"


async def test_unsupported_type_lists_allowed_extensions(client):
    response = await upload(client, filename="konspekt.docx")
    assert response.json()["detail"]["params"] == {"allowed": [".md", ".pdf", ".txt"]}


async def test_too_large_file_is_rejected(client, files_dir, monkeypatch):
    monkeypatch.setattr(materials, "MAX_FILE_BYTES", len(PDF) - 1)
    response = await upload(client)
    assert response.status_code == 413
    assert response.json()["detail"] == {"code": "material_file_too_large", "params": {"max_mb": 20}}
    assert stored_files(files_dir) == []


@pytest.mark.parametrize(
    "body",
    [
        {"name": "", "text": "tekst"},
        {"name": "Märkmed", "text": "   "},
        {"name": "x" * 201, "text": "tekst"},
        {"name": "Märkmed"},
        {"name": "Märkmed", "text": "tekst", "extra": 1},
    ],
)
async def test_invalid_pasted_text_is_rejected(client, files_dir, body):
    response = await client.post("/api/materials/text", json=body)
    assert response.status_code == 422
    assert stored_files(files_dir) == []


async def test_too_long_pasted_text_is_rejected(client, files_dir, monkeypatch):
    response = await client.post(
        "/api/materials/text", json={"name": "Märkmed", "text": "a" * (materials.MAX_TEXT_LENGTH + 1)}
    )
    assert response.status_code == 422
    assert stored_files(files_dir) == []


async def test_failed_insert_removes_written_file(client, files_dir, monkeypatch):
    async def failing_commit(self):
        raise IntegrityError("insert", {}, Exception("fail"))

    monkeypatch.setattr(AsyncSession, "commit", failing_commit)
    with pytest.raises(IntegrityError):
        await upload(client)
    assert stored_files(files_dir) == []


async def test_material_is_renamed(client):
    material = await uploaded(client)
    response = await client.patch(f"/api/materials/{material['id']}", json={"name": " Bioloogia konspekt "})
    assert response.status_code == 200
    assert response.json()["name"] == "Bioloogia konspekt"
    assert response.json()["original_filename"] == "Konspekt.pdf"


@pytest.mark.parametrize("body", [{"name": "  "}, {"name": None}, {}, {"name": "a", "extra": 1}])
async def test_invalid_rename_is_rejected(client, body):
    material = await uploaded(client)
    response = await client.patch(f"/api/materials/{material['id']}", json=body)
    assert response.status_code == 422


async def test_deleting_removes_row_and_file(client, engine, files_dir):
    material = await uploaded(client)
    response = await client.delete(f"/api/materials/{material['id']}")
    assert response.status_code == 204
    assert await count(engine) == 0
    assert stored_files(files_dir) == []


async def test_missing_file_returns_404(client, files_dir):
    material = await uploaded(client)
    for path in stored_files(files_dir):
        path.unlink()
    response = await client.get(f"/api/materials/{material['id']}/file")
    assert (response.status_code, error_code(response)) == (404, "material_file_missing")


async def test_unknown_material_returns_404(client):
    response = await client.get("/api/materials/999/file")
    assert response.status_code == 404
    assert response.json()["detail"] == {"code": "material_not_found", "params": {"material_id": 999}}


async def test_other_users_material_is_hidden(client, other_client, engine, files_dir):
    material = await uploaded(client)

    assert (await other_client.get("/api/materials")).json() == []
    for response in (
        await other_client.get(f"/api/materials/{material['id']}/file"),
        await other_client.patch(f"/api/materials/{material['id']}", json={"name": "Võõras"}),
        await other_client.delete(f"/api/materials/{material['id']}"),
    ):
        assert (response.status_code, error_code(response)) == (404, "material_not_found")
    assert await count(engine) == 1
    assert len(stored_files(files_dir)) == 1
