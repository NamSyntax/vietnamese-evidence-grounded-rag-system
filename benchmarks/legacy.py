"""Recreate legacy retrieval with the original source and weights on a local Qdrant fixture.

Launch this file by absolute path with cwd and PYTHONPATH pointing at an export of
07ce38a. Use the archived Python environment, not v1's environment.
"""

import argparse
import asyncio
import json
import time
from pathlib import Path
from unittest.mock import patch

from qdrant_client import AsyncQdrantClient

from src.ingestion.pdf_loader import PDFIngestionPipeline
from src.ingestion.vector_store import VectorStoreManager
from src.retrieval.search_engine import RAGRetriever

ROWS = (1, 2, 3, 4, 5, 6, 7, 8, 10, 42, 49, 50)


async def main(corpus: Path, questions: Path, output: Path):
    rows = [json.loads(line) for line in questions.read_text().splitlines()]
    db = AsyncQdrantClient(":memory:")
    with (
        patch("src.ingestion.vector_store.AsyncQdrantClient", return_value=db),
        patch("src.retrieval.search_engine.AsyncQdrantClient", return_value=db),
    ):
        idx = VectorStoreManager()
        retrieve = RAGRetriever()
    name = "legacy"
    await idx.create_collection(name)
    start = time.perf_counter()
    docs = [
        c
        for p in sorted(corpus.glob("3375*.pdf"))
        for c in PDFIngestionPipeline().process_pdf(str(p))
    ]
    await idx.upsert_documents(docs, name, batch_size=8)
    count = (await db.count(name)).count
    if not count:
        raise RuntimeError("No points were indexed.")
    print(len(docs), count, "indexed in", time.perf_counter() - start, flush=True)
    with output.open("w") as stream:
        for n in ROWS:
            q = rows[n - 1]["question"]
            start = time.perf_counter()
            hits = await retrieve.search(q, name, top_k=8)
            row = {
                "row": n,
                "question": q,
                "ms": round(1000 * (time.perf_counter() - start), 1),
                "chunks": len(docs),
                "points": count,
                "hits": hits,
            }
            print(n, len(hits), row["ms"], flush=True)
            print(json.dumps(row, ensure_ascii=False), file=stream, flush=True)
    await db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for field in ["corpus", "questions", "output"]:
        parser.add_argument(field, type=Path)
    args = parser.parse_args()
    asyncio.run(main(args.corpus, args.questions, args.output))
