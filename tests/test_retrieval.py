from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

import pytest

from src.domain import Chunk, Hit, Region
from src.retrieval.lexical import index_text, remove_accents
from src.retrieval.neural import max_weights
from src.retrieval.search_engine import SearchEngine, fuse


def chunk(i: int, text: str, heading: str = "") -> Chunk:
    region = Region(i + 1, (0.1, 0.2, 0.9, 0.3))
    return Chunk(str(i), "doc", "v1", "example.pdf", i, text, (region,), heading)


def test_vietnamese_normalization(tmp_path: Path):
    assert remove_accents("Điều đất đai") == "Dieu dat dai"
    engine = SearchEngine(tmp_path)
    chunks = [
        chunk(1, "Đơn vị quản lý đất đai của Ủy ban nhân dân."),
        chunk(2, "Chủ sở hữu tài sản."),
        chunk(3, "Điểm đón khách du lịch."),
    ]
    for query in ("Quan ly dat dai", "UBND", "Đất đai"):
        assert engine.search("w", chunks, query)[0].chunk.id == "1"
    assert not engine.search("w", chunks, "telesales")
    assert not engine.search("w", chunks, "   ")
    assert not engine.search("w", chunks, "đất", limit=0)
    assert "Điều" not in index_text(chunks[0], True)


def test_accent_breaks_tie_and_preserves_original_text(tmp_path: Path):
    chunks = [chunk(0, "ma"), chunk(1, "má"), chunk(2, "mã")]
    result = SearchEngine(tmp_path).search("w", chunks, "MÃ")
    assert [h.chunk.text for h in result] == ["mã", "ma", "má"]


def test_identifiers_and_specific_clauses(tmp_path: Path):
    engine = SearchEngine(tmp_path)
    chunks = [
        chunk(1, "Thủ tục", "Điều 12 › Khoản 1"),
        chunk(2, "Thủ tục", "Điều 2 › Khoản 12"),
        chunk(3, "Thủ tục", "Điều 12 › Khoản 2"),
    ]
    assert engine.search("w", chunks, "khoan 2 dieu 12")[0].chunk == chunks[2]
    docs = [replace(c, name=f"{i}/2024/NĐ-CP.pdf") for i, c in enumerate(chunks, 1)]
    assert engine.search("w", docs, "3/2024/ND-CP")[0].chunk == docs[2]


def test_deduplication_keeps_different_conditions_and_versions(tmp_path: Path):
    engine = SearchEngine(tmp_path)
    chunks = [
        chunk(0, "Phí 100 đồng"),
        chunk(1, "Phí  100 đồng"),
        chunk(2, "Phí 101 đồng"),
        chunk(3, "Không nộp phí 100 đồng"),
        replace(chunk(4, "Phí 100 đồng"), version="v2"),
    ]
    trace: dict[str, list[str]] = {}
    hits = engine.search("w", chunks, "phí", trace=trace)
    assert len(hits) == 4
    assert set(trace["selected"]) == {"0", "2", "3", "4"}
    assert trace["selected"] == [h.chunk.id for h in hits]
    assert len(trace["lexical"]) == len(trace["fused"]) == 5
    assert len(engine.search("w", chunks, "phí", deduplicate=False)) == 5
    engine.search("w", chunks, " ", trace=trace)
    assert not trace


def test_cache_uses_workspace_version_and_selected_ids(tmp_path: Path):
    engine = SearchEngine(tmp_path)
    original = chunk(1, "bằng chứng")
    newer = replace(original, version="v2", text="ngoại lệ")
    assert engine.search("w", [original], "bằng")
    assert not engine.search("w", [newer], "bằng")
    assert not engine.search("other", [replace(newer, version="v1")], "bằng")
    assert not engine.search("w", [original], "ngoại")
    assert not engine.search("w", [chunk(2, "Điều khoản")], "bằng")
    engine.delete("w", "v1")
    assert all(key[0] != "w" for key in engine._corpora)
    for i in range(10):
        engine.search(str(i), [original], "bằng")
    assert len(engine._corpora) <= 4
    engine.close()
    assert not engine._corpora


def test_same_version_neighbors_and_bounded_citation(tmp_path: Path):
    entries = [
        chunk(0, "Áp dụng theo khoản 2 Điều 14 của luật này."),
        chunk(1, "Riêng trường hợp khẩn cấp."),
        replace(chunk(2, "Văn bản khác", "Điều 14"), document_id="other"),
        replace(chunk(3, "Bản cũ", "Điều 14"), version="old"),
        chunk(4, "Mức đóng góp cụ thể.", "Điều 14 › Khoản 2"),
    ]
    engine = SearchEngine(tmp_path)
    anchors = [Hit(entries[0], 0.9)]
    assert [h.chunk for h in engine.neighbors(entries, anchors)] == [entries[1]]
    assert engine.neighbors(entries, anchors, limit=0) == []
    assert [h.chunk for h in engine.follow_up("w", entries, "mức", anchors, limit=1)] == [
        entries[4]
    ]
    assert engine.follow_up("w", entries[1:], "mức", anchors) == []


def test_lexical_thread_isolation(tmp_path: Path):
    engine = SearchEngine(tmp_path)

    def read(i: int):
        words = f"phiên {i}"
        entry = chunk(i, words)
        return engine.search(str(i), [entry], words)[0].chunk.id

    with ThreadPoolExecutor(max_workers=8) as pool:
        assert list(pool.map(read, range(32))) == list(map(str, range(32)))


def test_invalid_inputs_and_mode(tmp_path: Path):
    engine = SearchEngine(tmp_path)
    row = chunk(0, "thử")
    with pytest.raises(ValueError):
        engine.index("w", "v2", [row])
    with pytest.raises(ValueError):
        engine.index("w", "v1", [row, row])
    with pytest.raises(ValueError):
        engine.search("w", [row], "thử", mode="dense")
    with pytest.raises(ValueError):
        engine.search("", [row], "thử")
    with pytest.raises(ValueError):
        engine.delete("w", "")


def test_sparse_max_and_fusion():
    assert max_weights([0, 3, 3, 4, 5], [1.0, 0.5, 0.4, 0, -0.2], {0}) == {3: 0.5}
    channels = {"lexical": {"1": 100.0, "2": 60.0}, "dense": {"3": 0.9, "2": 0.8}}
    assert list(fuse(channels, "rrf", 1)) == ["2"]
    assert list(fuse(channels, "weighted", 1)) == ["3"]
    assert list(fuse(channels, "rrf", 3)) == ["2", "1", "3"]


def test_reference_coverage_requires_all_spans_and_keeps_boundaries():
    from benchmarks.retrieval import coverage

    left = "một hai ba bốn năm sáu bảy tám chín mười"
    right = "điều kiện thứ hai áp dụng với doanh nghiệp"
    assert coverage([left, right], [left]) == {"rank90": 0, "exact": 0, "coverage_pct": 0.0}
    assert coverage([left, right], [right, left]) == {
        "rank90": 2,
        "exact": 2,
        "coverage_pct": 100.0,
    }
    assert coverage([left], ["một hai ba bốn năm", "sáu bảy tám chín mười"])["coverage_pct"] == 33.3
    assert coverage([left], ["một hai ba bốn năm sáu bảy", "bốn năm sáu bảy tám chín mười"]) == {
        "rank90": 2,
        "exact": 0,
        "coverage_pct": 100.0,
    }
    assert coverage([right], [left] * 8 + [right])["rank90"] == 0
