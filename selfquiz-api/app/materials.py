import asyncio
import io
from datetime import datetime
from pathlib import Path, PurePath
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, StringConstraints
from pypdf import PdfReader, PdfWriter
from pypdf.errors import PyPdfError
from sqlalchemy import select

from app.auth import CurrentUserDep
from app.claude import MAX_PDF_PAGES, PDF_MEDIA_TYPE, SourceMaterial
from app.config import get_settings
from app.db import Db
from app.errors import http_error
from app.models import Material, User

TEXT_TYPE = "text/plain; charset=utf-8"
MEDIA_TYPES = {".pdf": PDF_MEDIA_TYPE, ".txt": TEXT_TYPE, ".md": "text/markdown; charset=utf-8"}
MAX_FILE_MB = 20
MAX_FILE_BYTES = MAX_FILE_MB * 1024 * 1024
MAX_TEXT_LENGTH = 1_000_000
PDF_MAGIC = b"%PDF-"
NAME_MAX_LENGTH = 200
FILENAME_MAX_LENGTH = 255

MaterialName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=NAME_MAX_LENGTH)]
MaterialText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_TEXT_LENGTH)]

router = APIRouter(prefix="/api/materials", tags=["materials"])


class MaterialOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    original_filename: str | None
    media_type: str
    size_bytes: int
    page_count: int | None
    created_at: datetime


class MaterialTextCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: MaterialName
    text: MaterialText


class MaterialUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: MaterialName


def suffix(filename: str) -> str:
    return PurePath(filename).suffix.lower()


def check_filename(filename: str | None) -> str:
    if (
        filename is None
        or not 0 < len(filename) <= FILENAME_MAX_LENGTH
        or any(char in filename for char in "/\\")
        or any(ord(char) < 32 for char in filename)
        or not PurePath(filename).stem.strip()
    ):
        raise http_error(422, "material_invalid_file")
    if suffix(filename) not in MEDIA_TYPES:
        raise http_error(422, "material_file_type_unsupported", allowed=sorted(MEDIA_TYPES))
    return filename


def pdf_page_count(content: bytes) -> int:
    if not content.startswith(PDF_MAGIC):
        raise http_error(422, "material_invalid_file")
    try:
        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted:
            raise http_error(422, "material_pdf_encrypted")
        page_count = len(reader.pages)
    except (PyPdfError, ValueError) as error:
        raise http_error(422, "material_invalid_file") from error
    if page_count == 0:
        raise http_error(422, "material_invalid_file")
    return page_count


def check_text(content: bytes) -> None:
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        raise http_error(422, "material_invalid_file")
    if not text.strip():
        raise http_error(422, "material_invalid_file")


def default_name(filename: str) -> str:
    return PurePath(filename).stem.strip()[:NAME_MAX_LENGTH]


def user_dir(user_id: int) -> Path:
    return get_settings().files_dir / str(user_id)


def stored_path(material: Material) -> Path:
    return user_dir(material.user_id) / material.stored_filename


def write_file(path: Path, content: bytes) -> None:
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(content)


def pdf_pages(reader: PdfReader, first: int, last: int) -> bytes:
    writer = PdfWriter()
    for index in range(first - 1, last):
        writer.add_page(reader.pages[index])
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def read_source(material: Material, page_from: int | None = None, page_to: int | None = None) -> SourceMaterial:
    path = stored_path(material)
    if not path.is_file():
        raise http_error(404, "material_file_missing")
    content = path.read_bytes()
    if material.media_type != PDF_MEDIA_TYPE:
        if page_from is not None or page_to is not None:
            raise http_error(422, "material_pages_not_pdf")
        return SourceMaterial(name=material.name, media_type=material.media_type, content=content)
    reader = PdfReader(io.BytesIO(content))
    page_count = len(reader.pages)
    first = page_from or 1
    last = page_to or page_count
    if not 1 <= first <= last <= page_count:
        raise http_error(422, "material_page_range_invalid", page_count=page_count)
    if last - first + 1 > MAX_PDF_PAGES:
        raise http_error(
            422, "material_too_many_pages", pages=last - first + 1, max_pages=MAX_PDF_PAGES, page_count=page_count
        )
    if (first, last) == (1, page_count):
        return SourceMaterial(name=material.name, media_type=material.media_type, content=content)
    return SourceMaterial(
        name=material.name,
        media_type=material.media_type,
        content=pdf_pages(reader, first, last),
        first_page=first,
        last_page=last,
    )


async def find_material(db: Db, user: User, material_id: int) -> Material:
    material = await db.scalar(select(Material).where(Material.id == material_id, Material.user_id == user.id))
    if material is None:
        raise http_error(404, "material_not_found", material_id=material_id)
    return material


async def owned_material(material_id: int, user: CurrentUserDep, db: Db) -> Material:
    return await find_material(db, user, material_id)


OwnedMaterial = Annotated[Material, Depends(owned_material)]


async def save_material(
    db: Db,
    user: User,
    name: str,
    original_filename: str | None,
    extension: str,
    content: bytes,
    page_count: int | None = None,
) -> Material:
    stored_filename = f"{uuid4().hex}{extension}"
    material = Material(
        user_id=user.id,
        name=name,
        original_filename=original_filename,
        stored_filename=stored_filename,
        media_type=MEDIA_TYPES[extension],
        size_bytes=len(content),
        page_count=page_count,
    )
    path = user_dir(user.id) / stored_filename
    await asyncio.to_thread(write_file, path, content)
    try:
        db.add(material)
        await db.commit()
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    await db.refresh(material)
    return material


@router.get("", response_model=list[MaterialOut])
async def list_materials(user: CurrentUserDep, db: Db) -> list[Material]:
    materials = await db.scalars(
        select(Material).where(Material.user_id == user.id).order_by(Material.created_at.desc(), Material.id.desc())
    )
    return list(materials)


@router.post("", status_code=201, response_model=MaterialOut)
async def upload_material(
    file: Annotated[UploadFile, File()],
    user: CurrentUserDep,
    db: Db,
    name: Annotated[MaterialName | None, Form()] = None,
) -> Material:
    filename = check_filename(file.filename)
    extension = suffix(filename)
    content = await file.read(MAX_FILE_BYTES + 1)
    if len(content) > MAX_FILE_BYTES:
        raise http_error(413, "material_file_too_large", max_mb=MAX_FILE_MB)
    page_count = None
    if extension == ".pdf":
        page_count = await asyncio.to_thread(pdf_page_count, content)
    else:
        check_text(content)
    return await save_material(
        db, user, name or default_name(filename), filename, extension, content, page_count
    )


@router.post("/text", status_code=201, response_model=MaterialOut)
async def create_text_material(body: MaterialTextCreate, user: CurrentUserDep, db: Db) -> Material:
    return await save_material(db, user, body.name, None, ".txt", body.text.encode("utf-8"))


@router.get("/{material_id}/file")
async def get_material_file(material: OwnedMaterial, download: bool = False) -> FileResponse:
    path = stored_path(material)
    if not path.is_file():
        raise http_error(404, "material_file_missing")
    return FileResponse(
        path,
        media_type=material.media_type,
        filename=material.original_filename or f"{material.name}.txt",
        content_disposition_type="attachment" if download else "inline",
    )


@router.patch("/{material_id}", response_model=MaterialOut)
async def update_material(body: MaterialUpdate, material: OwnedMaterial, db: Db) -> Material:
    material.name = body.name
    await db.commit()
    await db.refresh(material)
    return material


@router.delete("/{material_id}", status_code=204)
async def delete_material(material: OwnedMaterial, db: Db) -> Response:
    path = stored_path(material)
    await db.delete(material)
    await db.commit()
    path.unlink(missing_ok=True)
    return Response(status_code=204)
