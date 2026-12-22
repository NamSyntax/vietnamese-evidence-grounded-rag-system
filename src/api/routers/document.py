import asyncio
import re
import shutil
import uuid
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Form, HTTPException, UploadFile, Response
from pydantic import BaseModel

from src.api.dependencies import Core, Owner
from src.infrastructure.library import Missing

router = APIRouter(tags=["Library"])
DEMO = Path(__file__).resolve().parents[3] / "data" / "handbook.pdf"


class DocumentInfo(BaseModel):
    id: str
    version: str
    name: str
    status: Literal["queued", "processing", "failed", "partial", "ready"]
    pages: int
    chunks: int
    ocr_pages: list[int]
    warnings: list[str]
    error: str | None


@router.post("/sessions", status_code=201)
async def create_session(core: Core) -> dict[str, str]:
    return {"token": core.library.issue(core.settings.session_ttl_hours)}


@router.get("/documents", response_model=list[DocumentInfo])
async def list_documents(core: Core, owner: Owner):
    return core.library.documents(owner)


async def queue(
    core: Core,
    owner: Owner,
    name: str,
    upload: UploadFile | None = None,
    replace_id: str | None = None,
):
    version = str(uuid.uuid4())
    path = core.library.file(version)
    try:
        if upload is None:
            await asyncio.to_thread(shutil.copyfile, DEMO, path)
        else:
            limit = core.settings.max_upload_mb * 1024**2
            if upload.size is not None and upload.size > limit:
                raise HTTPException(413, "Tệp quá lớn.")
            header = await upload.read(5)
            if not header.startswith(b"%PDF-"):
                raise HTTPException(415, "Nội dung không phải là PDF.")
            with path.open("xb") as out:
                out.write(header)
                while data := await upload.read(1024**2):
                    if out.tell() + len(data) > limit:
                        raise HTTPException(413, "Tệp quá lớn.")
                    await asyncio.to_thread(out.write, data)
        doc = core.library.enqueue(owner, version, name, replace_id)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    core.jobs.wake.set()
    return next(d for d in core.library.documents(owner) if d["id"] == doc)


@router.post("/documents", status_code=202, response_model=DocumentInfo)
async def add_document(
    core: Core, owner: Owner, file: UploadFile, replace_id: str | None = Form(None)
):
    name = re.split(r"[\\/]", file.filename or "")[-1].strip()
    if not name.lower().endswith(".pdf") or len(name) > 200 or not name.isprintable():
        raise HTTPException(415, "Chọn tệp .pdf có tên hợp lệ.")
    return await queue(core, owner, name, file, replace_id)


@router.post("/demo", status_code=202, response_model=DocumentInfo)
async def demo(core: Core, owner: Owner):
    return await queue(core, owner, "Sổ tay nhân viên.pdf")


@router.get("/documents/{doc}/pdf", response_class=Response)
async def open_source(core: Core, owner: Owner, doc: str, version: str):
    if core.library.snapshot(owner, [doc])[doc] != version:
        raise Missing
    try:
        content = await asyncio.to_thread(core.library.file(version).read_bytes)
    except FileNotFoundError:
        raise Missing from None
    if core.library.snapshot(owner, [doc])[doc] != version:
        raise Missing
    return Response(
        content, media_type="application/pdf", headers={"Content-Disposition": "inline"}
    )


async def remove(core: Core, owner: str, doc: str | None = None) -> Response:
    complete = await core.remove(owner, doc)
    if not complete:
        return Response(status_code=202, headers={"X-Cleanup": "pending"})
    return Response(status_code=204)


@router.delete("/documents/{doc}")
async def remove_document(core: Core, owner: Owner, doc: str):
    return await remove(core, owner, doc)


@router.delete("/sessions/current")
async def clear_session(core: Core, owner: Owner):
    return await remove(core, owner)
