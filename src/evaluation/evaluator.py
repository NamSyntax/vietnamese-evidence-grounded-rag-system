"""Four evidence conditions, same question. Scores check literal facts, not semantic truth."""

import argparse
import asyncio
import hashlib
import json
import math
import re
from pathlib import Path
from time import perf_counter

from src.core.config import Settings
from src.domain import Chunk, Hit, Region
from src.generation.generator import Generator
from src.retrieval.lexical import normalize
from src.retrieval.search_engine import SearchEngine

CONDITIONS = ("oracle", "retrieved", "removed", "empty")


def score(row: dict, condition: str, result: dict, packed: list[Chunk]) -> dict:
    sources = result["sources"]
    labels = [s["id"] for s in sources]
    markers = set(map(int, re.findall(r"\[(\d+)\]", result["answer"])))
    valid = (
        set(labels) == markers
        and labels == list(range(1, len(labels) + 1))
        and all(
            any(s["version"] == c.version and s["text"] == c.text for c in packed) for s in sources
        )
    )
    refusal = result["status"] == "abstained"
    positive = condition in ("oracle", "retrieved")
    answered = (
        result["status"] == "answered"
        and any(s["text"] == row["evidence"] for s in sources)
        and all(normalize(str(t)) in normalize(result["answer"]) for t in row["required"])
    )
    return {
        "valid": valid,
        "status": result["status"],
        "ok": valid and (answered if positive else refusal and not sources),
    }


def summarize(records: list[dict]) -> dict:
    report: dict = {}
    for condition in CONDITIONS:
        group = [r for r in records if r["condition"] == condition]
        done = [r for r in group if "error" not in r]
        if not group:
            continue
        times = sorted(r["ms"] for r in done)
        report[condition] = {
            "ok": sum(r["ok"] for r in done),
            "n": len(done),
            "errors": len(group) - len(done),
            "invalid": sum(not r["valid"] for r in done),
            "abstained": sum(r["status"] == "abstained" for r in done),
        }
        if times:
            report[condition].update(
                {f"p{k}_ms": times[math.ceil(k * len(times) / 100) - 1] for k in (50, 95)}
            )
    sides = [
        {r["id"]: r["ok"] for r in records if r["condition"] == side and "error" not in r}
        for side in ("retrieved", "removed")
    ]
    ids = sides[0].keys() & sides[1].keys()
    report["pairs"] = {"ok": sum(all(s[i] for s in sides) for i in ids), "n": len(ids)}
    return report


async def evaluate(args: argparse.Namespace) -> None:
    settings = Settings(
        generator="ollama" if args.model else "extractive", model=args.model or "none"
    )
    generator = Generator(settings)
    engine = SearchEngine(settings.data_dir)
    dataset = args.input.read_bytes()
    rows = [json.loads(line) for line in dataset.splitlines() if line.strip()][: args.limit]
    report = {
        "dataset_sha256": hashlib.sha256(dataset).hexdigest(),
        "model": settings.model,
        "generator": settings.generator,
        "context": settings.context_tokens,
    }
    records: list[dict] = []
    try:
        for i, row in enumerate(rows):
            key = row["id"]
            q = row["question"]

            def passage(text: str, pos: int) -> Chunk:
                ident = f"{key}-{pos}"
                return Chunk(ident, ident, ident, "sample", 0, text, (Region(1, (0, 0, 1, 1)),))

            fact = passage(row["evidence"], i % 2)
            other = passage(row["distractor"], 1 - i % 2)
            for condition in args.conditions:
                start = perf_counter()
                record: dict = {"id": key, "family": row["family"], "condition": condition}
                hits = []
                if condition == "oracle":
                    hits = [Hit(fact, 1)]
                elif condition != "empty":
                    chunks = (
                        sorted([fact, other], key=lambda c: c.id)
                        if condition == "retrieved"
                        else [other]
                    )
                    hits = engine.search("test", chunks, q, limit=8)
                context = generator.budget(q, hits)
                if condition == "retrieved":
                    record["rank"] = next(
                        (k for k, h in enumerate(hits, 1) if h.chunk == fact), None
                    )
                    record["packed"] = fact in context
                try:
                    result = await generator.generate(q, context)
                    record.update(score(row, condition, result, context))
                    if args.answers:
                        record["answer"] = result["answer"]
                except Exception as exc:
                    record["error"] = type(exc).__name__
                    if not records:
                        raise
                record["ms"] = round((perf_counter() - start) * 1000, 2)
                records.append(record)
            if (i + 1) % 5 == 0:
                print(i + 1, summarize(records), flush=True)
    finally:
        await generator.close()
        engine.close()
    report["metrics"] = summarize(records)
    report["records"] = records
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n")
    print(report["metrics"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--model", help="Ollama tag. Omit for local extraction.")
    parser.add_argument("--conditions", nargs="+", choices=CONDITIONS, default=CONDITIONS)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--answers", action="store_true")
    asyncio.run(evaluate(parser.parse_args()))
