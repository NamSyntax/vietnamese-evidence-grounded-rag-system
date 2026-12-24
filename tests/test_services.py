"""Opt-in network integration tests. Never clear shared databases or use production scopes."""

import os
from contextlib import closing
from pathlib import Path
from uuid import uuid4

import pytest

from src.core.cache import AnswerCache
from src.domain import Chunk
from src.retrieval.neural import Embedding

pytestmark = pytest.mark.integration


def service_url(name: str) -> str:
    if url := os.getenv(name):
        return url
    pytest.skip(f"Set {name} to run the live integration test")


def test_qdrant_http_scopes_upsert_search_and_delete(tmp_path: Path) -> None:
    url = service_url("VEGRAG_TEST_QDRANT_URL")
    from src.retrieval.vectors import VectorIndex

    collection = f"vegrag_test_{uuid4().hex}"
    alice, bob = uuid4().hex, uuid4().hex
    current, old = uuid4().hex, uuid4().hex
    document = uuid4().hex
    a = Chunk("a", document, current, "A", 0, "Lịch làm việc", ())
    b = Chunk("b", document, current, "B", 1, "Địa chỉ", ())
    previous = Chunk("a", document, old, "A", 0, "Lịch cũ", ())
    match = Embedding([1.0, 0.0] + [0.0] * 1022, {1: 1.0})
    other = Embedding([0.0, 1.0] + [0.0] * 1022, {2: 1.0})
    channels = ("dense", "sparse")

    with closing(VectorIndex(tmp_path, url, collection)) as index:
        try:
            index.write(alice, [a, b], [other, match])
            index.write(alice, [previous], [match])
            index.write(bob, [a], [match])
            index.write(alice, [a, b], [match, other])
            index.verify(alice, current, 2)
            best = index.search(alice, [a, b], match, channels, 1)
            assert set(best) == set(channels)
            assert all(list(scores) == ["a"] for scores in best.values())
            subset = index.search(alice, [b], other, channels, 2)
            assert all(list(scores) == ["b"] for scores in subset.values())

            index.delete(alice, current)
            index.verify(alice, current, 0)
            with pytest.raises(RuntimeError, match="incomplete"):
                index.search(alice, [a], match, channels, 1)
            assert "a" in index.search(alice, [previous], match, channels, 1)["sparse"]
            assert "a" in index.search(bob, [a], match, channels, 1)["dense"]
        finally:
            index.client.delete_collection(collection)


async def test_redis_cache_isolates_sessions_and_purges_only_owner() -> None:
    cache = AnswerCache(service_url("VEGRAG_TEST_REDIS_URL"))
    alice, bob = uuid4().hex, uuid4().hex
    document, current, old = uuid4().hex, uuid4().hex, uuid4().hex
    request = {"question": "Khi nào nhận hồ sơ?"}
    a = cache.key(alice, {document: current}, "test", request)
    previous = cache.key(alice, {document: old}, "test", request)
    b = cache.key(bob, {document: current}, "test", request)

    try:
        await cache.set(a, {"answer": "Sáng thứ Hai"})
        assert await cache.get(a) == {"answer": "Sáng thứ Hai"}
        assert await cache.client.ttl(a) > 0
        assert await cache.get(previous) is None
        assert await cache.get(b) is None
        await cache.set(previous, {"answer": "Thứ Ba"})
        await cache.set(b, {"answer": "Thứ Tư"})
        await cache.purge(alice)
        assert not await cache.client.exists(a, previous)
        assert await cache.get(b) == {"answer": "Thứ Tư"}
    finally:
        try:
            await cache.client.delete(a, previous, b)
        finally:
            await cache.close()
