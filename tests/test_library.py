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


def test_recovery_only_cleans_application_files(setup):
    lib, _ = setup
    user_pdf = lib.files / "personal.pdf"
    user_pdf.write_bytes(b"mine")
    unknown = lib.file(str(uuid.uuid4()))
    unknown.write_bytes(b"incomplete")
    abandoned = lib.files / ".vegrag-parse-abc"
    abandoned.mkdir()
    (abandoned / "parsed.json").write_bytes(b"private")
    lib.recover()
    assert user_pdf.exists() and not unknown.exists() and not abandoned.exists()


async def test_revoke_stops_active_parser_not_worker(setup, monkeypatch):
    lib, owner = setup
    jobs = Jobs(Settings(data_dir=lib.path.parent), lib, Mock(), AnswerCache(None))
    doc, version = create(lib, owner)
    started = asyncio.Event()
    stopped = asyncio.Event()

    async def slow(*_):
        started.set()
        try:
            await asyncio.sleep(10)
        finally:
            stopped.set()

    monkeypatch.setattr("src.application.jobs.parse", slow)
    worker = asyncio.create_task(jobs.ingest(lib.claim("lexical")))
    await asyncio.wait_for(started.wait(), 1)
    await jobs.cancel(set(lib.revoke(owner, doc)))
    await asyncio.wait_for(worker, 1)
    assert stopped.is_set() and not worker.cancelled()
    await jobs.collect()
    assert not lib.file(version).exists()


async def test_revocation_before_generation_never_sends_context(tmp_path, monkeypatch):
    from src.application.qa import Application, Question
    from unittest.mock import AsyncMock

    core = Application(
        Settings(data_dir=tmp_path, mode="lexical", generator="ollama", redis_url=None)
    )
    try:
        owner = core.library.authenticate(core.library.issue(1))
        d, _ = create(core.library, owner)
        publish(core.library)
        outbound = AsyncMock()
        monkeypatch.setattr(core.generator.client, "post", outbound)
        stream = core.ask(owner, Question(query="Nội dung lặp lại là gì?", document_ids=[d]))
        assert (await anext(stream))["type"] == "progress"
        assert (await anext(stream))["type"] == "progress"
        await core.remove(owner)
        with pytest.raises(Missing):
            await anext(stream)
        outbound.assert_not_called()
        assert core.inflight == 0
    finally:
        await core.close()


async def test_revoke_does_not_wait_for_indexing_an_unrelated_document(tmp_path):
    from src.application.qa import Application

    core = Application(Settings(data_dir=tmp_path, mode="lexical", redis_url=None))
    try:
        owner = core.library.authenticate(core.library.issue(1))
        d, version = create(core.library, owner)
        publish(core.library)
        async with core.jobs.lock:
            assert not await asyncio.wait_for(core.remove(owner, d), 1)
            with pytest.raises(Missing):
                core.library.snapshot(owner, [d])
            assert core.jobs.wake.is_set()
        await core.jobs.collect()
        assert not core.library.file(version).exists()
    finally:
        await core.close()
