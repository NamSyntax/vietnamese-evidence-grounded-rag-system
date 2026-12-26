"""Audit public context coverage through the default QA path in an isolated local workspace."""

import argparse
import asyncio
import csv
import runpy
import shutil
import uuid
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import duckdb
import pymupdf

from benchmarks.retrieval import AUDIT, grams, normalized_words
from src.application.qa import Application, Question
from src.core.config import Settings
from src.domain import Chunk


def norm(text: str) -> str:
    return " " + " ".join(normalized_words(text)) + " "


class Corpus:
    """Align each annotation to a whole PDF before looking at any search result."""

    def __init__(self, files: list[Path], chunks: list[Chunk]):
        deheader = runpy.run_path(str(AUDIT / "reproduce.py"))["deheader"]
        self.pages: list[str] = []
        self.docs: dict[str, str] = {}
        for path in files:
            with pymupdf.open(path) as pdf:
                pages = [deheader(p.get_text()) for p in pdf]
            self.pages.extend(norm(text) for text in pages)
            self.docs[path.name] = norm("\n".join(pages))
        self.chunks = {c.id: c for c in chunks}
        self.text = {c.id: norm(c.text) for c in chunks}
        self.grams = {c.id: grams(c.text) for c in chunks}
        self.pool = set().union(*self.grams.values())

    def score(self, contexts: list[str], stages: dict[str, list[Chunk]]) -> dict[str, int]:
        spans = [norm(t) for t in contexts]
        targets = [grams(t) for t in contexts]
        if not spans or not all(targets):
            raise ValueError("Expected at least five words in each annotated context")
        sources = [{name for name, doc in self.docs.items() if s in doc} for s in spans]
        aligned = all(sources)
        values = {
            "references": len(spans),
            "in_full": int(aligned),
            "in_pages": int(all(any(s in p for p in self.pages) for s in spans)),
            "pool90": int(all(len(g & self.pool) >= 0.9 * len(g) for g in targets)),
        }
        for name, chunks in stages.items():
            observed = set().union(*(self.grams[c.id] for c in chunks))
            values[f"all90_{name}"] = int(all(len(g & observed) >= 0.9 * len(g) for g in targets))
            if name not in ("50", "prompt"):
                continue
            values[f"exact_{name}"] = int(
                all(any(s in self.text[c.id] for c in chunks) for s in spans)
            )
            # Only count a reference as recovered when its text came from an aligned PDF.
            documents = {c.name for c in chunks}
            count = 0
            for source, gold in zip(sources, targets, strict=True):
                found = set().union(*(self.grams[c.id] for c in chunks if c.name in source))
                count += int(len(found & gold) >= 0.9 * len(gold))
            values[f"docs_{name}"] = int(all(s & documents for s in sources)) if aligned else -1
            values[f"refs90_{name}"] = count if aligned else -1
        return values


async def ingest(app: Application, owner: str, files: list[Path]) -> list[str]:
    docs = []
    for path in files:
        # Reproducible passage identifiers for any tied BM25 scores.
        version = str(uuid.uuid5(uuid.NAMESPACE_URL, path.name))
        shutil.copyfile(path, app.library.file(version))
        docs.append(app.library.enqueue(owner, version, path.name))
        job = app.library.claim(app.jobs.profile)
        if job is None:
            raise RuntimeError("Expected one job per document")
        await app.jobs.ingest(job)
        app.library.snapshot(owner, docs)
    return docs


async def measure(app: Application, files: list[Path], parquet: Path) -> list[dict[str, int]]:
    owner = app.library.authenticate(app.library.issue(1))
    ids = await ingest(app, owner, files)
    snapshot = app.library.snapshot(owner, ids)
    chunks = app.library.chunks(owner, snapshot)
    corpus = Corpus(files, chunks)
    rows = duckdb.read_parquet(str(parquet)).fetchall()
    if Counter(r[3] for r in rows) != {"factoid": 142, "multi-hop": 103, "unanswerable": 175}:
        raise ValueError("Expected the pinned 420-row dataset")
    results = []
    print(f"{len(chunks)} passages, {len(rows)} questions", flush=True)
    for n, (query, contexts, _, label) in enumerate(rows, 1):
        item = Question(query=query, document_ids=ids)
        # Observe real calls, including follow-up routing. All three wrappers delegate.
        with (
            patch.object(app.engine, "search", wraps=app.engine.search) as search,
            patch.object(app.generator, "budget", wraps=app.generator.budget) as budget,
            patch.object(app.generator, "generate", wraps=app.generator.generate) as generate,
        ):
            async for _ in app.ask(owner, item, use_cache=False):
                pass
            ranks = search.call_args_list[0].kwargs["trace"] if search.called else {}
            stages = {
                "50": [corpus.chunks[k] for k in ranks.get("lexical", [])],
                "8": [corpus.chunks[k] for k in ranks.get("selected", [])],
                "expanded": [h.chunk for h in budget.call_args.args[1]] if budget.called else [],
                "prompt": generate.call_args.args[1] if generate.called else [],
            }
        results.append(
            {
                "row": n,
                "answerable": int(label != "unanswerable"),
                "multihop": int(label == "multi-hop"),
                "searched": int(bool(ranks)),
                "added": len(stages["expanded"]) - len(stages["8"]),
                "packed": len(stages["prompt"]),
                **corpus.score(contexts, stages),
            }
        )
        if n % 100 == 0:
            print(n, flush=True)
    return results


async def run(args: argparse.Namespace) -> None:
    manifest = runpy.run_path(str(AUDIT / "reproduce.py"))
    manifest["inputs"](args.corpus)
    files = [args.corpus / f for f in manifest["FILES"] if f.startswith("3")]
    with TemporaryDirectory() as tmp:
        # model_construct uses declared defaults and ignores local .env and service URLs.
        app = Application(Settings.model_construct(data_dir=Path(tmp), ocr=False))
        try:
            results = await measure(app, files, args.corpus / "data.parquet")
        finally:
            await app.close()

    with (AUDIT / "evidence.csv").open(encoding="utf-8") as file:
        prior = {int(r["row_1based"]): r for r in csv.DictReader(file)}
    for r in results:
        if r["answerable"] and any(
            int(prior[r["row"]][field]) != r[field] for field in ("in_full", "in_pages")
        ):
            raise ValueError(f"Field alignment changed on row {r['row']}")
    with args.output.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(results[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(results)
    print(args.output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path)
    parser.add_argument("--output", type=Path, default=Path("audit.csv"))
    asyncio.run(run(parser.parse_args()))
