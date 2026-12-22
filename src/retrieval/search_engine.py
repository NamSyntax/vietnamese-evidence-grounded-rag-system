"""Workspace-scoped retrieval. Scores are ordering signals, not proof of support."""

import re
from collections import OrderedDict, defaultdict
from pathlib import Path
from threading import Lock
from typing import TYPE_CHECKING

from src.domain import Chunk, Hit
from src.retrieval.lexical import BM25, index_text, normalize, remove_accents
from src.retrieval.neural import BGEEncoder, BGEReranker, Embedding

if TYPE_CHECKING:
    from src.retrieval.vectors import VectorIndex


CHANNELS = {
    "lexical": ("lexical",),
    "dense": ("dense",),
    "sparse": ("sparse",),
    "bge": ("dense", "sparse"),
    "dense_lexical": ("lexical", "dense"),
    "hybrid": ("lexical", "dense", "sparse"),
}
FUSIONS = {"rrf", "weighted"}
_REFERENCE = re.compile(
    r"\b(?:theo|tai|chieu|quy dinh o)\s+(?:quy dinh tai\s+)?(?:diem \w+ )?"
    r"(?:khoan \d+[a-z]? )?dieu (\d+[a-z]?)\b"
)
_ARTICLE = re.compile(r"\bdieu (\d+[a-z]?)\b")
type _ScopeKey = tuple[str, tuple[tuple[str, str, int], ...]]


def fuse(branches: dict[str, dict[str, float]], method: str, limit: int) -> dict[str, float]:
    """RRF(k=60) or range-normalized interpolation. Preserve original single-channel scores."""
    if method not in FUSIONS:
        raise ValueError(f"Unknown fusion: {method}")
    if len(branches) == 1:
        return dict(list(next(iter(branches.values())).items())[:limit])
    totals: dict[str, float] = defaultdict(float)
    for channel, ranked in branches.items():
        if not ranked:
            continue
        weight = {"lexical": 0.3, "dense": 0.5, "sparse": 0.2}[channel]
        low, high = min(ranked.values()), max(ranked.values())
        for rank, (key, score) in enumerate(ranked.items(), 1):
            if method == "rrf":
                totals[key] += 1 / (60 + rank)
            else:
                totals[key] += weight * ((score - low) / (high - low) if high > low else 1.0)
    return dict(sorted(totals.items(), key=lambda pair: (-pair[1], pair[0]))[:limit])


def _distinct(hits: list[Hit], limit: int) -> list[Hit]:
    """Drop only normalized exact repeats within a version. Keep numbers and exceptions."""
    result: list[Hit] = []
    seen = set()
    for hit in hits:
        chunk = hit.chunk
        key = (chunk.version, chunk.heading, " ".join(chunk.text.split()))
        if key not in seen:
            result.append(hit)
            seen.add(key)
        if len(result) == limit:
            break
    return result


class SearchEngine:
    """Single-process service. The caller authorizes and pins immutable source versions."""

    def __init__(
        self,
        data_dir: Path,
        *,
        mode: str = "lexical",
        qdrant_url: str | None = None,
        rerank: bool = False,
        device: str = "cpu",
        fusion: str = "rrf",
        candidate_limit: int = 50,
        rerank_limit: int = 20,
        include_headings: bool = True,
        model_path: str = "BAAI/bge-m3",
        reranker_path: str = "BAAI/bge-reranker-v2-m3",
        collection: str = "vegrag_bge_m3_v1",
        batch_size: int = 8,
        offline: bool = True,
    ):
        if mode not in CHANNELS or fusion not in FUSIONS:
            raise ValueError("Unknown search mode or fusion")
        if min(batch_size, candidate_limit, rerank_limit) <= 0:
            raise ValueError("Batch size and candidate limits must be positive")
        self.mode, self.fusion, self.rerank = mode, fusion, rerank
        self.device, self.offline, self.batch_size = device, offline, batch_size
        self.model_path, self.reranker_path = model_path, reranker_path
        self.collection, self.qdrant_url = collection, qdrant_url
        self.vector_path = data_dir / "qdrant"
        self.include_headings = include_headings
        self.candidate_limit, self.rerank_limit = candidate_limit, rerank_limit
        self._corpora: OrderedDict[_ScopeKey, BM25] = OrderedDict()
        self._encoder: BGEEncoder | None = None
        self._reranker: BGEReranker | None = None
        self._vectors: VectorIndex | None = None
        # Serialize one GPU batch at a time. Queries can interleave with long index jobs.
        self._model_lock, self._cache_lock = Lock(), Lock()
        self._vector_lock, self._mutation_lock = Lock(), Lock()

    def _vector_index(self) -> "VectorIndex":
        if self._vectors is None:
            from src.retrieval.vectors import VectorIndex

            self._vectors = VectorIndex(self.vector_path, self.qdrant_url, self.collection)
        return self._vectors

    def _encode(self, texts: list[str]) -> list[Embedding]:
        with self._model_lock:
            if self._encoder is None:
                self._encoder = BGEEncoder(str(self.model_path), self.device, self.offline)
            return self._encoder.encode(texts)

    def _clear(self, workspace: str) -> None:
        with self._cache_lock:
            for key in list(self._corpora):
                if key[0] == workspace:
                    del self._corpora[key]

    def index(self, workspace: str, version: str, chunks: list[Chunk]) -> None:
        if not workspace or not version or not chunks or any(c.version != version for c in chunks):
            raise ValueError("Expected the complete, nonempty set of chunks for one version")
        if len({c.id for c in chunks}) != len(chunks) or any(not c.id for c in chunks):
            raise ValueError("Chunk IDs must be present and unique")
        with self._mutation_lock:
            self._clear(workspace)
            if self.mode == "lexical":
                return  # SQLite holds the immutable text. Build BM25 on first scoped read.
            for start in range(0, len(chunks), self.batch_size):
                batch = chunks[start : start + self.batch_size]
                embeddings = self._encode([index_text(c, self.include_headings) for c in batch])
                with self._vector_lock:
                    self._vector_index().write(workspace, batch, embeddings)
            with self._vector_lock:
                self._vector_index().verify(workspace, version, len(chunks))

    def delete(self, workspace: str, version: str) -> None:
        if not workspace or not version:
            raise ValueError("Deletion requires an explicit workspace and version")
        with self._mutation_lock:
            self._clear(workspace)
            with self._vector_lock:
                if self._vectors or self.vector_path.exists() or self.mode != "lexical":
                    self._vector_index().delete(workspace, version)

    def _lexical(self, workspace: str, chunks: list[Chunk]) -> BM25:
        key = (
            workspace,
            tuple((c.version, c.id, hash((c.name, c.text, c.heading))) for c in chunks),
        )
        with self._cache_lock:
            if key not in self._corpora:
                self._corpora[key] = BM25(chunks, self.include_headings)
                if len(self._corpora) > 4:
                    self._corpora.popitem(last=False)
            self._corpora.move_to_end(key)
            return self._corpora[key]

    def _reranked(self, query: str, hits: list[Hit]) -> list[Hit]:
        candidates = hits[: self.rerank_limit]
        ranked: list[Hit] = []
        for start in range(0, len(candidates), self.batch_size):
            chunks = [h.chunk for h in candidates[start : start + self.batch_size]]
            with self._model_lock:
                if self._reranker is None:
                    self._reranker = BGEReranker(str(self.reranker_path), self.device, self.offline)
                scores = self._reranker.score(
                    query, [index_text(c, self.include_headings) for c in chunks]
                )
            ranked.extend(Hit(c, s) for c, s in zip(chunks, scores, strict=True))
        return sorted(ranked, key=lambda h: -h.score)

    def search(
        self,
        workspace: str,
        chunks: list[Chunk],
        query: str,
        *,
        limit: int = 8,
        trace: dict[str, list[str]] | None = None,
        score_trace: dict[str, dict[str, float]] | None = None,
        mode: str | None = None,
        rerank: bool | None = None,
        fusion: str | None = None,
        deduplicate: bool = True,
    ) -> list[Hit]:
        if trace is not None:
            trace.clear()
        if score_trace is not None:
            score_trace.clear()
        if not workspace or any(not c.version for c in chunks):
            raise ValueError("Retrieval requires authorized versioned chunks")
        query = query.strip()
        if not chunks or limit <= 0 or not query:
            return []
        selected_mode = self.mode if mode is None else mode
        if selected_mode not in CHANNELS or (self.mode == "lexical" and selected_mode != "lexical"):
            raise ValueError("Requested mode is not configured for this index")
        by_id = {c.id: c for c in chunks}
        if len(by_id) != len(chunks):
            raise ValueError("Chunk IDs must be unique across eligible versions")
        channels = CHANNELS[selected_mode]
        rankings: dict[str, dict[str, float]] = {}
        if "lexical" in channels:
            rankings["lexical"] = self._lexical(workspace, chunks).search(
                query, self.candidate_limit
            )
        neural = tuple(c for c in channels if c != "lexical")
        if neural:
            embedding = self._encode([query])[0]
            with self._vector_lock:
                rankings.update(
                    self._vector_index().search(
                        workspace, chunks, embedding, neural, self.candidate_limit
                    )
                )
        if score_trace is not None:
            score_trace.update(rankings)
        scores = fuse(rankings, self.fusion if fusion is None else fusion, self.candidate_limit)
        hits = [Hit(by_id[key], score) for key, score in scores.items()]
        should_rerank = self.rerank if rerank is None else rerank
        if should_rerank:
            hits = self._reranked(query, hits)
        result = _distinct(hits, limit) if deduplicate else hits[:limit]
        if trace is not None:
            trace.update({channel: list(values) for channel, values in rankings.items()})
            trace["fused"] = list(scores)
            trace["reranked"] = [h.chunk.id for h in hits]
            trace["selected"] = [h.chunk.id for h in result]
        return result

    @staticmethod
    def neighbors(chunks: list[Chunk], hits: list[Hit], *, limit: int = 2) -> list[Hit]:
        if limit <= 0:
            return []
        positions = {(c.document_id, c.version, c.position): c for c in chunks}
        seen = {h.chunk.id for h in hits}
        adjacent: list[Hit] = []
        for hit in hits:
            c = hit.chunk
            for offset in (1, -1):
                other = positions.get((c.document_id, c.version, c.position + offset))
                if other is not None and other.id not in seen:
                    adjacent.append(Hit(other, hit.score * 0.5))
                    seen.add(other.id)
                    if len(adjacent) >= limit:
                        return adjacent
        return adjacent

    def follow_up(
        self, workspace: str, chunks: list[Chunk], query: str, hits: list[Hit], *, limit: int = 3
    ) -> list[Hit]:
        """Resolve at most one explicit same-document citation, then fill from neighbors."""
        if not workspace or not hits or limit < 1:
            return []
        eligible = {c.id: c for c in chunks}
        anchors = [h for h in hits if eligible.get(h.chunk.id) == h.chunk]
        seen = {h.chunk.id for h in anchors}
        linked: list[Hit] = []
        for hit in anchors[:3]:
            ref = _REFERENCE.search(remove_accents(normalize(hit.chunk.text)))
            if ref is None:
                continue
            matches = []
            for c in chunks:
                if (c.document_id, c.version) != (hit.chunk.document_id, hit.chunk.version):
                    continue
                heading = remove_accents(normalize(c.heading or c.text[:120]))
                article = _ARTICLE.search(heading)
                if c.id not in seen and article and article[1] == ref[1]:
                    matches.append(c)
            if matches:
                linked = self.search(
                    workspace,
                    matches,
                    f"Điều {ref[1]} {query}",
                    limit=limit,
                    mode="lexical",
                    rerank=False,
                )
                break
        return linked + self.neighbors(chunks, anchors + linked, limit=limit - len(linked))

    def close(self) -> None:
        """Close after application workers drain."""
        with self._mutation_lock, self._vector_lock, self._model_lock, self._cache_lock:
            if self._vectors:
                self._vectors.close()
            self._vectors, self._encoder, self._reranker = None, None, None
            self._corpora.clear()
