"""Paired retrieval experiments on the public QA corpus, with no Web API or generator calls."""

import argparse
import csv
import json
import re
import runpy
import statistics
import time
import unicodedata
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.domain import Chunk
    from src.retrieval.search_engine import SearchEngine

AUDIT = Path(__file__).resolve().parents[1] / "docs" / "research-2026-12"
SCOPE = "retrieval-benchmark"
BUDGET = 2048


def prepare_legacy(corpus: Path, output: Path) -> None:
    """Requires the pre-1.0 checkout on PYTHONPATH. The audit pins all input SHA-256s."""
    audit = runpy.run_path(str(AUDIT / "reproduce.py"))
    audit["inputs"](corpus)
    _, _, orig, _, joined, articles, _ = audit["load"](corpus)
    output.write_text(
        json.dumps({"A": orig, "C": joined, "D": articles}, ensure_ascii=False), encoding="utf-8"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path)
    parser.add_argument("legacy", type=Path, nargs="?", help="Legacy splits JSON or hits JSONL")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--v1-only", action="store_true", help="Run all channels on v1 passages")
    mode.add_argument("--compare-legacy", action="store_true", help="Compare legacy.py hits")
    mode.add_argument("--prepare-legacy", action="store_true")
    mode.add_argument("--lexical-only", action="store_true", help="Time the v1 CPU default")
    parser.add_argument("--models", type=Path, default=Path("models"))
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--output", type=Path, default=Path("retrieval.csv"))
    args = parser.parse_args()
    if not (args.lexical_only or args.v1_only) and args.legacy is None:
        parser.error("Supply a legacy JSON path or select --v1-only or --lexical-only")
    if args.prepare_legacy:
        prepare_legacy(args.corpus, args.legacy)
    else:
        audit = runpy.run_path(str(AUDIT / "reproduce.py"))
        audit["inputs"](args.corpus)
        args.pdfs = [args.corpus / name for name in audit["FILES"] if name.startswith("3")]
        if args.lexical_only:
            run_lexical(args)
        else:
            run(args)


def normalized_words(text: str) -> list[str]:
    clean = unicodedata.normalize("NFC", text).casefold()
    return re.findall(r"\w+", re.sub(r"\[chunk\s+\d+\]:?", " ", clean))


def grams(text: str) -> set[tuple[str, ...]]:
    words = normalized_words(text)
    return {tuple(words[i : i + 5]) for i in range(len(words) - 4)}


def evidence(gold: list[set[tuple[str, ...]]], observed: set[tuple[str, ...]]) -> int:
    return int(all(len(span & observed) >= 0.9 * len(span) for span in gold))


def questions(corpus: Path) -> list[tuple[int, str, str, list[set[tuple[str, ...]]]]]:
    import duckdb

    with (AUDIT / "evidence.csv").open(encoding="utf-8") as file:
        ids = {int(r["row_1based"]) for r in csv.DictReader(file) if r["in_full"] == "1"}
    data = duckdb.read_parquet(str(corpus / "data.parquet")).fetchall()
    matched = [
        (i, label, q, [grams(t) for t in contexts])
        for i, (q, contexts, _, label) in enumerate(data, 1)
        if i in ids
    ]
    if len(matched) != 238 or any(not all(targets) for _, _, _, targets in matched):
        raise ValueError("Expected the 238 aligned questions from the pinned PDF study")
    return matched


def load_chunks(args: argparse.Namespace, arm: str) -> list["Chunk"]:
    from src.domain import Chunk
    from src.ingestion.pdf_loader import extract_pdf

    if arm == "v1":
        return [
            Chunk(
                f"{name.stem[:5]}-{i:05}",
                name.stem,
                arm,
                name.name,
                i,
                p.text,
                p.regions,
                p.heading,
                p.kind,
            )
            for name in args.pdfs
            for i, p in enumerate(extract_pdf(name, ocr=False).passages)
        ]
    texts = json.loads(args.legacy.read_text(encoding="utf-8"))[arm]
    return [Chunk(f"{i:05}", "legacy", arm, "", i, text, ()) for i, text in enumerate(texts)]


def run_lexical(args: argparse.Namespace) -> None:
    """Time the public default separately from branch replay, including exact deduplication."""
    from src.retrieval.search_engine import SearchEngine

    chunks = load_chunks(args, "v1")
    pools = {c.id: grams(c.text) for c in chunks}
    queries = questions(args.corpus)
    with TemporaryDirectory() as tmp:
        engine = SearchEngine(Path(tmp))
        try:
            start = time.perf_counter()
            engine.index(SCOPE, "v1", chunks)
            engine.search(SCOPE, chunks, queries[0][2])
            cold = (time.perf_counter() - start) * 1000
            latencies = []
            passed, windowed = set(), set()
            for question_id, _, query, targets in queries:
                start = time.perf_counter()
                hits = engine.search(SCOPE, chunks, query)
                latencies.append((time.perf_counter() - start) * 1000)
                if evidence(targets, set().union(*(pools[h.chunk.id] for h in hits))):
                    passed.add(question_id)
                # Promote two adjacent child passages, preserving each individual source ID.
                near = engine.neighbors(chunks, hits[:3], limit=2)
                promoted = list(dict.fromkeys(h.chunk.id for h in hits[:3] + near + hits[3:]))
                if evidence(targets, set().union(*(pools[k] for k in promoted[:8]))):
                    windowed.add(question_id)
            p95 = statistics.quantiles(latencies, n=100, method="inclusive")[94]
            print(f"CPU lexical {len(chunks)} chunks, {len(passed)}/{len(queries)} at 8")
            print(f"cold={cold:.1f} p50={statistics.median(latencies):.1f} p95={p95:.1f} ms")
            print(f"With neighbors: {len(windowed)}/{len(queries)} at 8")
            print(f"Recovered {sorted(windowed - passed)}. Lost {sorted(passed - windowed)}.")
        finally:
            engine.close()


def variants(scores: dict[str, dict[str, float]], reranked: list[str]) -> dict[str, list[str]]:
    from src.retrieval.search_engine import CHANNELS, fuse

    # Replay exactly the same candidate scores for every fusion, avoiding extra model calls.
    variants = {
        mode: list(fuse({k: scores.get(k, {}) for k in channels}, "rrf", 50))
        for mode, channels in CHANNELS.items()
    }
    variants["weighted"] = list(fuse(scores, "weighted", 50))
    if reranked:
        variants["reranked"] = reranked
    return variants


def coverage(contexts: list[str], texts: list[str]) -> dict[str, int | float]:
    """Smallest prefix covering every annotation. Zero rank means absent from top eight."""
    spans = [grams(t) for t in contexts]
    if not spans or not all(spans):
        raise ValueError("Expected reference passages of at least five words")
    full = {" " + " ".join(normalized_words(t)) + " " for t in contexts}
    seen: set[tuple[str, ...]] = set()
    relaxed = exact = 0
    for rank, text in enumerate(texts[:8], 1):
        seen.update(grams(text))
        normalized = " " + " ".join(normalized_words(text)) + " "
        full = {span for span in full if span not in normalized}
        if not full and not exact:
            exact = rank
        if not relaxed and evidence(spans, seen):
            relaxed = rank
    return {
        "rank90": relaxed,
        "exact": exact,
        "coverage_pct": round(100 * min(len(s & seen) / len(s) for s in spans), 1),
    }


def compare_legacy(engine: "SearchEngine", args: argparse.Namespace) -> None:
    """Replay the twelve queries from legacy.py over the same two gazette PDFs."""
    import duckdb

    refs = duckdb.read_parquet(str(args.corpus / "data.parquet")).fetchall()
    old = [json.loads(line) for line in args.legacy.read_text(encoding="utf-8").splitlines()]
    if [item["row"] for item in old] != [1, 2, 3, 4, 5, 6, 7, 8, 10, 42, 49, 50]:
        raise ValueError("Expected twelve unmodified rows from benchmarks/legacy.py")
    args.pdfs = [p for p in args.pdfs if p.name.startswith("3375")]
    chunks = load_chunks(args, "v1")
    engine.index(SCOPE, "v1", chunks)
    print(f"Indexed {len(chunks)} v1 passages from {len(args.pdfs)} PDFs", flush=True)
    rows = []
    for item in old:
        n = item["row"]
        query, contexts, _, label = refs[n - 1]
        if item["question"] != query or item["points"] != 532 or item["chunks"] != 532:
            raise ValueError(f"Legacy inputs differ on row {n}")
        texts = {"legacy": [hit["content"] for hit in item["hits"]]}
        for name, mode, rerank in [("lexical", "lexical", False), ("reranked", "hybrid", True)]:
            hits = engine.search(SCOPE, chunks, query, mode=mode, rerank=rerank, limit=8)
            texts[name] = [hit.chunk.text for hit in hits]
        row: dict[str, int | float] = {"question_id": n, "answerable": int(label != "unanswerable")}
        for name, passages in texts.items():
            for metric, value in coverage(contexts, passages).items():
                row[f"{name}_{metric}"] = value
        rows.append(row)
        print(row, flush=True)
    with args.output.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def run_arm(
    engine: "SearchEngine", args: argparse.Namespace, arm: str
) -> list[dict[str, int | str]]:
    import torch
    from transformers import AutoTokenizer

    chunks = load_chunks(args, arm)
    tokenizer = AutoTokenizer.from_pretrained(args.models / "bge-m3", local_files_only=True)
    costs = {c.id: len(tokenizer.encode(c.text, add_special_tokens=False)) for c in chunks}
    pools = {c.id: grams(c.text) for c in chunks}
    corpus_grams = set().union(*pools.values())
    queries = questions(args.corpus)
    with_rerank = arm == "v1"
    t = time.perf_counter()
    engine.index(SCOPE, arm, chunks)
    index_seconds = time.perf_counter() - t
    print(f"{arm} index: {len(chunks)} chunks in {index_seconds:.1f}s", flush=True)
    engine.search(SCOPE, chunks, queries[0][2], rerank=with_rerank)
    latencies = []
    rows = []
    for n, (i, label, query, targets) in enumerate(queries, 1):
        scores: dict[str, dict[str, float]] = {}
        trace: dict[str, list[str]] = {}
        t = time.perf_counter()
        engine.search(
            SCOPE, chunks, query, limit=20, rerank=with_rerank, score_trace=scores, trace=trace
        )
        latencies.append((time.perf_counter() - t) * 1000)
        row: dict[str, int | str] = {
            "arm": arm,
            "question_id": i,
            "type": label,
            "pool": evidence(targets, corpus_grams),
        }
        rankings = variants(scores, trace["reranked"] if with_rerank else [])
        for name, keys in rankings.items():
            budget = BUDGET
            packed: set[tuple[str, ...]] = set()
            for key in keys[:20]:
                if costs[key] <= budget:
                    packed.update(pools[key])
                    budget -= costs[key]
            row[f"{name}_8"] = evidence(targets, set().union(*(pools[k] for k in keys[:8])))
            row[f"{name}_packed"] = evidence(targets, packed)
            if name == "hybrid":
                row["hybrid_50"] = evidence(targets, set().union(*(pools[k] for k in keys)))
        rows.append(row)
        if n % 50 == 0:
            print(f"{arm} {n}/{len(queries)} p50 {statistics.median(latencies):.1f}ms", flush=True)
    p95 = statistics.quantiles(latencies, n=100, method="inclusive")[94]
    peak = torch.cuda.max_memory_allocated() / 2**20 if args.device.startswith("cuda") else 0
    print(
        f"{arm} p50={statistics.median(latencies):.1f} p95={p95:.1f} ms peak={peak:.1f} MiB",
        flush=True,
    )
    print({key: sum(int(r[key]) for r in rows) for key in list(rows[0])[3:]}, flush=True)
    engine.delete(SCOPE, arm)
    return rows


def run(args: argparse.Namespace) -> None:
    from src.retrieval.search_engine import SearchEngine

    with TemporaryDirectory() as tmp:
        engine = SearchEngine(
            Path(tmp),
            mode="hybrid",
            device=args.device,
            model_path=str(args.models / "bge-m3"),
            reranker_path=str(args.models / "bge-reranker-v2-m3"),
        )
        try:
            if args.compare_legacy:
                compare_legacy(engine, args)
                return
            with args.output.open("w", encoding="utf-8", newline="") as file:
                writer = None
                for arm in ("v1",) if args.v1_only else ("v1", "A", "C", "D"):
                    rows = run_arm(engine, args, arm)
                    if writer is None:
                        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
                        writer.writeheader()
                    writer.writerows(rows)
                    file.flush()
        finally:
            engine.close()


if __name__ == "__main__":
    main()
