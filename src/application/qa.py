"""Single query path for the web API, CLI and evaluation."""

import asyncio
import hashlib
import re
import time
from collections.abc import AsyncGenerator
from typing import Literal

from pydantic import BaseModel, Field, ConfigDict

from src.application.jobs import Jobs
from src.core.cache import AnswerCache
from src.core.config import Settings
from src.generation.generator import Generator, response
from src.infrastructure.library import Busy, Library, Missing
from src.retrieval.search_engine import SearchEngine
from src.verification.support import safe_text, sufficient, tokens


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=4000)


class Question(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    query: str = Field(min_length=1, max_length=1500)
    document_ids: list[str] = Field(min_length=1, max_length=100)
    history: list[Turn] = Field(default_factory=list, max_length=6)


def resolve(item: Question) -> str | None:
    """History is a retrieval hint only. Never treat the previous answer as evidence."""
    text = item.query
    pronoun = re.search(
        r"\b(điều đó|khoản đó|trường hợp này|như vậy|việc đó|quy định này|nó|thì sao)\b", text, re.I
    )
    if len(tokens(text)) < 2 or pronoun:
        for turn in reversed(item.history):
            if turn.role == "user" and safe_text(turn.content):
                topic = turn.content[:300].rstrip(" ?!.")
                return f"{text.rstrip(' ?')} (ngữ cảnh: {topic})"
        if pronoun or not tokens(text):
            return None
    return text


class Application:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.library = Library(settings.data_dir, settings.max_documents)
        self.engine = SearchEngine(
            settings.data_dir,
            mode=settings.mode,
            device=settings.device,
            fusion=settings.fusion,
            rerank=settings.rerank,
            qdrant_url=settings.qdrant_url,
            model_path=str(settings.model_dir / "bge-m3"),
            reranker_path=str(settings.model_dir / "bge-reranker-v2-m3"),
        )
        self.cache = AnswerCache(settings.redis_url)
        self.jobs = Jobs(settings, self.library, self.engine, self.cache)
        self.generator = Generator(settings)
        self.profile = hashlib.sha256(settings.model_dump_json().encode()).hexdigest()
        self.inflight = 0

    async def close(self) -> None:
        await self.generator.close()
        await self.cache.close()
        await asyncio.to_thread(self.engine.close)

    async def remove(self, owner: str, doc: str | None = None) -> bool:
        versions = set(self.library.revoke(owner, doc))
        await self.jobs.cancel(versions)
        if self.jobs.lock.locked():
            self.jobs.wake.set()
            return not versions
        await self.jobs.collect()
        return not any(v in versions for _, v, _ in self.library.pending())

    async def ask(
        self, owner: str, item: Question, *, use_cache: bool = True
    ) -> AsyncGenerator[dict]:
        if self.inflight >= self.settings.max_queries:
            raise Busy("Hệ thống đang bận. Vui lòng thử lại sau.")
        self.inflight += 1
        try:
            start = time.perf_counter()
            versions = self.library.snapshot(owner, item.document_ids)

            def check() -> None:
                if self.library.snapshot(owner, item.document_ids) != versions:
                    raise Missing

            key = self.cache.key(owner, versions, self.profile, item.model_dump())
            cached = await self.cache.get(key) if use_cache else None
            trace: dict = {
                "mode": self.settings.mode,
                "generator": self.settings.generator,
                "cache_hit": bool(cached),
            }
            if cached:
                check()
                yield {"type": "final", "data": {**cached, "trace": trace}}
                return
            query = resolve(item)
            if not query or not safe_text(query):
                yield {"type": "final", "data": {**response("clarify", [], []), "trace": trace}}
                return
            yield {"type": "progress", "data": "Đang tìm bằng chứng…"}
            chunks = await asyncio.to_thread(self.library.chunks, owner, versions)
            ranks: dict[str, list[str]] = {}
            hits = await asyncio.to_thread(
                self.engine.search, owner, chunks, query, limit=self.settings.top_k, trace=ranks
            )
            additional = []
            if hits and (
                not any(sufficient(query, h.chunk.text) for h in hits[:3])
                or re.search(r"\b(?:điều|khoản|ngoại lệ|liên quan|so sánh)\b", query, re.I)
            ):
                additional = await asyncio.to_thread(
                    self.engine.follow_up, owner, chunks, query, hits, limit=3
                )
            trace["retrieved"] = len(hits)
            trace["extra"] = len(additional)
            trace["candidates"] = {k: len(v) for k, v in ranks.items()}
            check()
            context = await asyncio.to_thread(
                self.generator.budget, query, hits[:3] + additional + hits[3:]
            )
            trace["packed"] = len(context)
            trace["retrieval_ms"] = round((time.perf_counter() - start) * 1000, 2)
            yield {"type": "progress", "data": "Đang kiểm tra câu trả lời với tài liệu…"}
            check()
            result = await self.generator.generate(query, context, before_send=check, trace=trace)
            trace["total_ms"] = round((time.perf_counter() - start) * 1000, 2)
            check()
            if use_cache and self.cache.client and not self.jobs.lock.locked():
                async with self.jobs.lock:
                    check()
                    await self.cache.set(key, result)
            for paragraph in result["answer"].splitlines(keepends=True):
                check()
                yield {"type": "content", "data": paragraph}
            check()
            yield {"type": "final", "data": {**result, "trace": trace}}
        finally:
            self.inflight -= 1
