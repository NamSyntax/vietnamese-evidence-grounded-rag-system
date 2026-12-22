import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from src.domain import Chunk
from src.retrieval.neural import Embedding
from src.retrieval.search_engine import SearchEngine


def samples(version: str = "a") -> list[Chunk]:
    return [
        Chunk("key0", "law", version, "", 0, "Ủy ban nhân dân cấp giấy phép môi trường.", ()),
        Chunk("key1", "law", version, "", 1, "Bảo hiểm y tế và sức khỏe.", ()),
        Chunk("key2", "law", version, "", 2, "Học phí đại học.", ()),
    ]


class TestEncoder:
    def encode(self, texts):
        result = []
        for text in texts:
            axis = 1 if "bảo hiểm" in text.lower() else 0
            dense = [0.0] * 1024
            dense[axis] = 1.0
            result.append(Embedding(dense, {axis: 1.0}))
        return result


class TestReranker:
    def score(self, query, texts):
        return [1.0 if "Học phí" in text else 0.1 for text in texts]


@pytest.fixture
def engine(tmp_path, monkeypatch):
    pytest.importorskip("qdrant_client")
    monkeypatch.setattr("src.retrieval.search_engine.BGEEncoder", lambda *args: TestEncoder())
    monkeypatch.setattr("src.retrieval.search_engine.BGEReranker", lambda *args: TestReranker())
    obj = SearchEngine(tmp_path, mode="hybrid", batch_size=2)
    try:
        yield obj
    finally:
        obj.close()


def test_workspace_version_and_id_filters_persist_across_reopen(tmp_path: Path, engine):
    for owner, version in [("x", "a"), ("x", "b"), ("y", "a")]:
        engine.index(owner, version, samples(version))
    engine.index("x", "a", samples())  # idempotent retry
    engine.close()
    reopened = SearchEngine(tmp_path, mode="hybrid")
    try:
        chunks = samples()
        trace: dict[str, list[str]] = {}
        for mode in ["hybrid", "dense", "sparse", "bge", "dense_lexical"]:
            hits = reopened.search("x", chunks, "bảo hiểm", trace=trace, mode=mode)
            assert hits[0].chunk == chunks[1]
            assert trace["selected"][0] == "key1"
        subset = reopened.search("x", chunks[:1], "bảo hiểm", mode="dense")
        assert [h.chunk for h in subset] == [chunks[0]]
        assert reopened.search("x", chunks, "học phí", rerank=True)[0].chunk == chunks[2]
        reopened.delete("x", "a")
        reopened.delete("x", "a")
        with pytest.raises(RuntimeError, match="incomplete"):
            reopened.search("x", chunks, "bảo hiểm")
        assert reopened.search("y", chunks, "bảo hiểm")[0].chunk == chunks[1]
        assert reopened.search("x", samples("b"), "bảo hiểm")[0].chunk.version == "b"
    finally:
        reopened.close()


def test_vector_batch_failure_and_incomplete_writes(engine, monkeypatch):
    calls = 0

    def encode(texts):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("batch failed")
        return TestEncoder().encode(texts)

    with monkeypatch.context() as m:
        m.setattr(engine, "_encode", encode)
        with pytest.raises(RuntimeError, match="batch failed"):
            engine.index("x", "a", samples())
    with pytest.raises(RuntimeError, match="incomplete"):
        engine.search("x", samples(), "bảo hiểm")
    engine.delete("x", "a")
    with monkeypatch.context() as m:
        m.setattr(engine._vectors, "write", lambda *args: None)
        with pytest.raises(RuntimeError, match="read-back"):
            engine.index("x", "a", samples())


def test_vector_worker_thread_handoff(engine):
    with ThreadPoolExecutor(max_workers=4) as pool:
        pool.submit(engine.index, "x", "a", samples()).result()
        results = list(pool.map(lambda _: engine.search("x", samples(), "bảo hiểm"), range(10)))
        assert all(hits[0].chunk.id == "key1" for hits in results)
        pool.submit(engine.delete, "x", "a").result()


@pytest.mark.integration
def test_local_bge_models(tmp_path: Path):
    directory = os.getenv("VEGRAG_MODEL_DIR")
    if not directory:
        pytest.skip("Configure VEGRAG_MODEL_DIR with BGE-M3 and bge-reranker-v2-m3 weights")
    engine = SearchEngine(
        tmp_path,
        mode="hybrid",
        rerank=True,
        model_path=str(Path(directory) / "bge-m3"),
        reranker_path=str(Path(directory) / "bge-reranker-v2-m3"),
        device=os.getenv("VEGRAG_DEVICE", "cpu"),
    )
    try:
        engine.index("x", "a", samples())
        trace: dict[str, list[str]] = {}
        hits = engine.search("x", samples(), "Cơ quan nào cấp giấy phép môi trường?", trace=trace)
        assert hits[0].chunk.id == "key0"
        assert all(trace[k] for k in ("lexical", "dense", "sparse", "reranked"))
        engine.delete("x", "a")
    finally:
        engine.close()
