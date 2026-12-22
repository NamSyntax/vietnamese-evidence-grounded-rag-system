"""Private optional adapter. All access is serialized by SearchEngine, including local SQLite."""

import json
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from qdrant_client import QdrantClient, models

from src.domain import Chunk
from src.retrieval.neural import Embedding


def _scope(workspace: str, versions: list[str]) -> models.Filter:
    if not workspace or not versions or not all(versions):
        raise ValueError("An explicit workspace and document version are required")
    return models.Filter(
        must=[
            models.FieldCondition(key="workspace", match=models.MatchValue(value=workspace)),
            models.FieldCondition(key="version", match=models.MatchAny(any=versions)),
        ]
    )


def _point_id(workspace: str, chunk: Chunk) -> str:
    identity = json.dumps([workspace, chunk.version, chunk.id], separators=(",", ":"))
    return str(uuid5(NAMESPACE_URL, "vegrag:" + identity))


def _sparse(embedding: Embedding) -> models.SparseVector:
    return models.SparseVector(
        indices=list(embedding.sparse.keys()), values=list(embedding.sparse.values())
    )


class VectorIndex:
    def __init__(self, path: Path, url: str | None, collection: str):
        self.collection = collection
        self.client = (
            QdrantClient(url=url, timeout=30)
            if url
            else QdrantClient(path=str(path), force_disable_check_same_thread=True)
        )
        try:
            if not self.client.collection_exists(collection):
                self.client.create_collection(
                    collection,
                    vectors_config={
                        "dense": models.VectorParams(size=1024, distance=models.Distance.COSINE)
                    },
                    sparse_vectors_config={"sparse": models.SparseVectorParams()},
                )
                if url:
                    for key in ("workspace", "version"):
                        self.client.create_payload_index(
                            collection, key, field_schema=models.PayloadSchemaType.KEYWORD
                        )
        except Exception:
            self.client.close()
            raise

    def write(self, workspace: str, chunks: list[Chunk], embeddings: list[Embedding]) -> None:
        points = [
            models.PointStruct(
                id=_point_id(workspace, chunk),
                vector={"dense": embedding.dense, "sparse": _sparse(embedding)},
                payload={"workspace": workspace, "version": chunk.version, "chunk": chunk.id},
            )
            for chunk, embedding in zip(chunks, embeddings, strict=True)
        ]
        result = self.client.upsert(self.collection, points, wait=True)
        if result.status != models.UpdateStatus.COMPLETED:
            raise RuntimeError("Qdrant did not confirm the batch")

    def verify(self, workspace: str, version: str, expected_count: int) -> None:
        count = self.client.count(
            self.collection, count_filter=_scope(workspace, [version]), exact=True
        ).count
        if count != expected_count:
            raise RuntimeError(f"Qdrant read-back expected {expected_count} points, got {count}")

    def delete(self, workspace: str, version: str) -> None:
        result = self.client.delete(self.collection, _scope(workspace, [version]), wait=True)
        if result.status != models.UpdateStatus.COMPLETED:
            raise RuntimeError("Qdrant did not confirm deletion")
        self.verify(workspace, version, 0)

    def search(
        self,
        workspace: str,
        chunks: list[Chunk],
        query: Embedding,
        channels: tuple[str, ...],
        limit: int,
    ) -> dict[str, dict[str, float]]:
        allowed = {chunk.id: chunk.version for chunk in chunks}
        scope = _scope(workspace, sorted(set(allowed.values())))
        # Fail closed on migrations, interrupted jobs or an empty replacement database.
        # The common whole-version path avoids membership scans over thousands of IDs.
        count = self.client.count(self.collection, count_filter=scope, exact=True).count
        if count > len(chunks):
            scope = models.Filter(
                must=[
                    scope,
                    models.HasIdCondition(has_id=[_point_id(workspace, c) for c in chunks]),
                ]
            )
            count = self.client.count(self.collection, count_filter=scope, exact=True).count
        if count != len(chunks):
            raise RuntimeError(
                "Qdrant index incomplete for the selected versions. Reindex required."
            )
        channels = tuple(c for c in channels if c == "dense" or query.sparse)
        if not channels:
            return {}
        requests = [
            models.QueryRequest(
                query=query.dense if c == "dense" else _sparse(query),
                using=c,
                filter=scope,
                limit=limit,
                with_payload=True,
                with_vector=False,
            )
            for c in channels
        ]
        result = self.client.query_batch_points(self.collection, requests)
        rankings: dict[str, dict[str, float]] = {}
        for channel, response in zip(channels, result, strict=True):
            scores: dict[str, float] = {}
            for point in response.points:
                payload = point.payload or {}
                key = payload.get("chunk")
                if (
                    payload.get("workspace") != workspace
                    or key not in allowed
                    or payload.get("version") != allowed[key]
                ):
                    raise RuntimeError("Unexpected Qdrant scope")
                scores[key] = point.score
            rankings[channel] = scores
        return rankings

    def close(self) -> None:
        self.client.close()
