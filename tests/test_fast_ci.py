from unittest.mock import AsyncMock
from src.core.cache import AnswerCache


async def test_cache_fails_open_and_keys_pin_evidence():
    request = {"query": "thời hạn?", "history": []}
    cache = AnswerCache(None)
    key = cache.key("A", {"doc": "v1"}, "v1", request)
    assert key != cache.key("A", {"doc": "v2"}, "v1", request)
    assert key != cache.key("B", {"doc": "v1"}, "v1", request)
    assert key != cache.key("A", {"doc": "v1"}, "v2", request)
    assert key != cache.key("A", {"doc": "v1"}, "v1", {**request, "history": ["old"]})
    cache.client = AsyncMock()
    cache.client.get.side_effect = ConnectionError("down")
    cache.client.set.side_effect = ConnectionError("down")
    assert await cache.get(key) is None
    await cache.set(key, {})
