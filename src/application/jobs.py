"""Persistent ingestion jobs with atomic publication and retryable resource cleanup."""

import asyncio
import json
import logging
import sys
import tempfile
import uuid
from pathlib import Path
from typing import TYPE_CHECKING

from src.core.cache import AnswerCache
from src.core.config import Settings
from src.domain import Chunk, Extraction, Passage, Region
from src.infrastructure.library import Job, Library, Missing

if TYPE_CHECKING:
    from src.retrieval.search_engine import SearchEngine

logger = logging.getLogger(__name__)


async def parse(path: Path, settings: Settings) -> Extraction:
    with tempfile.TemporaryDirectory(dir=path.parent, prefix=".vegrag-parse-") as tmp:
        target = Path(tmp) / "parsed.json"
        proc = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "src.application.extract",
            str(path),
            str(target),
            str(int(settings.ocr)),
            str(settings.max_pages),
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            await asyncio.wait_for(proc.wait(), timeout=settings.ingest_timeout)
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
        if proc.returncode or not target.exists():
            raise ValueError("Không thể đọc PDF. Hãy kiểm tra tệp và cấu hình OCR.")
        data = json.loads(await asyncio.to_thread(target.read_text, encoding="utf-8"))
        if "error" in data:
            raise ValueError(data["error"])
        passages = [
            Passage(p["text"], tuple(Region(**r) for r in p["regions"]), p["heading"], p["kind"])
            for p in data["passages"]
        ]
        return Extraction(data["pages"], passages, data["warnings"], data["ocr_pages"])


def to_chunks(job: Job, result: Extraction) -> list[Chunk]:
    chunks = []
    for i, p in enumerate(result.passages):
        if not p.text.strip() or not p.regions:
            raise ValueError("Đoạn văn bản thiếu nội dung hoặc vị trí.")
        for r in p.regions:
            x0, y0, x1, y1 = r.rect
            if not (1 <= r.page <= result.pages and 0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
                raise ValueError("Không xác định được vị trí bằng chứng.")
        key = str(uuid.uuid5(uuid.UUID(job.version), str(i)))
        chunks.append(
            Chunk(key, job.document, job.version, job.name, i, p.text, p.regions, p.heading, p.kind)
        )
    if not chunks:
        raise ValueError("Không đọc được văn bản có thể sử dụng.")
    return chunks


class Jobs:
    def __init__(
        self, settings: Settings, library: Library, engine: "SearchEngine", cache: AnswerCache
    ):
        self.settings = settings
        self.library = library
        self.engine = engine
        self.cache = cache
        self.wake = asyncio.Event()
        self.parsers: dict[str, asyncio.Task[Extraction]] = {}
        # Prevent publishing a stale index after the corresponding delete has completed.
        self.lock = asyncio.Lock()
        self.profile = (
            "lexical"
            if settings.mode == "lexical"
            else f"bge-m3-v1:{settings.qdrant_url or 'embedded'}"
        )
        self.library.bind(self.profile)
        self.library.recover()

    async def ingest(self, job: Job) -> None:
        try:
            if job.attempts > 3:
                raise ValueError("Tác vụ bị gián đoạn nhiều lần. Hãy tải lại tệp.")
            parser = asyncio.create_task(parse(self.library.file(job.version), self.settings))
            self.parsers[job.version] = parser
            try:
                extracted = await parser
            except asyncio.CancelledError:
                # Revoking one upload must not stop the worker. Server shutdown still propagates.
                current = asyncio.current_task()
                if current is not None and current.cancelling():
                    raise
                return
            finally:
                del self.parsers[job.version]
            chunks = to_chunks(job, extracted)
            async with self.lock:
                if not any(
                    d["version"] == job.version for d in self.library.documents(job.workspace)
                ):
                    return
                await asyncio.to_thread(self.engine.index, job.workspace, job.version, chunks)
                await asyncio.to_thread(self.library.publish, job, extracted, chunks)
        except Missing:
            return
        except (ValueError, TimeoutError) as exc:
            self.library.fail(job, str(exc) or "Quá thời gian đọc tài liệu.")
        except Exception:
            logger.exception("Ingestion failed on attempt %s", job.attempts)
            self.library.fail(
                job,
                "Lập chỉ mục thất bại. Hãy kiểm tra dịch vụ và thử lại.",
                retry=job.attempts < 2,
            )

    async def cancel(self, versions: set[str]) -> None:
        tasks = [task for version, task in self.parsers.items() if version in versions]
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def collect(self) -> None:
        async with self.lock:
            for owner, version, profile in self.library.pending():
                try:
                    self.library.file(version).unlink(missing_ok=True)
                    if profile:
                        await asyncio.to_thread(self.engine.delete, owner, version)
                    await self.cache.purge(owner)
                except Exception:
                    logger.warning("Resource cleanup pending for %s", version, exc_info=True)
                    self.library.collected(version, False)
                else:
                    self.library.collected(version, True)

    async def run(self) -> None:
        while True:
            self.wake.clear()
            try:
                self.library.expire()
                await self.collect()
                if job := self.library.claim(self.profile):
                    await self.ingest(job)
                    continue
            except Exception:
                logger.exception("Worker iteration failed")
            try:
                await asyncio.wait_for(self.wake.wait(), timeout=15)
            except TimeoutError:
                pass
