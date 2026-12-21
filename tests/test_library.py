import asyncio
import uuid
from unittest.mock import Mock

import pytest

from src.application.jobs import Jobs, to_chunks
from src.core.cache import AnswerCache
from src.core.config import Settings
from src.domain import Extraction, Passage, Region
from src.infrastructure.library import Library, Missing


@pytest.fixture
def setup(tmp_path):
    lib = Library(tmp_path)
    token = lib.issue(2)
    return lib, lib.authenticate(token)


def create(lib, owner, replace=None):
    ver = str(uuid.uuid4())
    lib.file(ver).write_bytes(b"example")
    doc = lib.enqueue(owner, ver, "example.pdf", replace)
    return doc, ver


def result():
    return Extraction(
        2, [Passage("Lặp lại cùng nội dung.", (Region(i, (0, 0, 1, 1)),)) for i in [1, 2]], [], []
    )


def publish(lib):
    job = lib.claim("lexical")
    lib.publish(job, result(), to_chunks(job, result()))


def test_versioned_sources_and_isolation(setup):
    lib, owner = setup
    d, v = create(lib, owner)
    publish(lib)
    snapshot = lib.snapshot(owner, [d])
    with pytest.raises(Missing):
        lib.snapshot(lib.authenticate(lib.issue(2)), [d])
    hits = lib.chunks(owner, snapshot)
    assert len({h.id for h in hits}) == 2
    assert hits[1].regions[0].page == 2
    _, v2 = create(lib, owner, d)
    assert lib.snapshot(owner, [d]) == {d: v}
    publish(lib)
    assert lib.snapshot(owner, [d]) == {d: v2}
    with pytest.raises(Missing):
        lib.chunks(owner, snapshot)
    assert lib.pending() == [(owner, v, "lexical")]


def test_failed_replacement_retains_old_and_recovers_interrupted_job(setup):
    lib, owner = setup
    d, v = create(lib, owner)
    publish(lib)
    create(lib, owner, d)
    lib.claim("lexical")
    lib.recover()
    job = lib.claim("lexical")
    assert job.attempts == 2
    lib.fail(job, "error")
    assert lib.snapshot(owner, [d]) == {d: v}
    doc = lib.documents(owner)[0]
    assert doc["status"] == "partial" and doc["version"] == v


async def test_index_failure_never_ready(setup, monkeypatch):
    lib, owner = setup
    engine = Mock()
    engine.index.side_effect = RuntimeError("offline")
    jobs = Jobs(Settings(data_dir=lib.path.parent), lib, engine, AnswerCache(None))
    monkeypatch.setattr(
        "src.application.jobs.parse", lambda *args: asyncio.sleep(0, result=result())
    )
    d, _ = create(lib, owner)
    for expected in ["queued", "failed"]:
        await jobs.ingest(lib.claim("lexical"))
        assert lib.documents(owner)[0]["status"] == expected
    with pytest.raises(Missing):
        lib.snapshot(owner, [d])


async def test_revoked_job_and_cleanup_retries(setup):
    lib, owner = setup
    engine = Mock()
    jobs = Jobs(Settings(data_dir=lib.path.parent), lib, engine, AnswerCache(None))
    d, v = create(lib, owner)
    job = lib.claim("lexical")
    lib.revoke(owner)
    with pytest.raises(Missing):
        lib.publish(job, result(), to_chunks(job, result()))
    engine.delete.side_effect = ConnectionError()
    await jobs.collect()
    assert lib.pending() and not lib.file(v).exists()
    engine.delete.side_effect = None
    await jobs.collect()
    assert not lib.pending()
    with pytest.raises(Missing):
        lib.snapshot(owner, [d])
