"""Optional answer cache. Session authorization and live version checks are external."""

import json
import logging
from hashlib import sha256
from typing import Any

logger = logging.getLogger(__name__)


class AnswerCache:
    def __init__(self, url: str | None):
        self.client: Any = None
        if url:
            from redis.asyncio import Redis

            self.client = Redis.from_url(
                url, socket_timeout=1, socket_connect_timeout=1, decode_responses=True
            )

    @staticmethod
    def key(owner: str, versions: dict[str, str], profile: str, request: dict) -> str:
        body = json.dumps([versions, profile, request], sort_keys=True, ensure_ascii=False)
        return f"vegrag:v1:{owner}:{sha256(body.encode()).hexdigest()}"

    async def get(self, key: str) -> dict | None:
        if self.client:
            try:
                value = await self.client.get(key)
                if value:
                    return json.loads(value)
            except Exception:
                logger.warning("Cache read unavailable", exc_info=True)
        return None

    async def set(self, key: str, value: dict) -> None:
        if self.client:
            try:
                await self.client.set(key, json.dumps(value, ensure_ascii=False), ex=900)
            except Exception:
                logger.warning("Cache write unavailable", exc_info=True)

    async def purge(self, owner: str) -> None:
        if self.client:
            async for key in self.client.scan_iter(match=f"vegrag:v1:{owner}:*", count=100):
                await self.client.delete(key)

    async def close(self) -> None:
        if self.client:
            await self.client.aclose()
