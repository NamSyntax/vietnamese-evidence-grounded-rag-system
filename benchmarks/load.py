"""Exercise a disposable CPU lexical server over loopback with real streamed HTTP requests."""

import argparse
import asyncio
import hashlib
import json
import math
import multiprocessing
import os
import platform
import socket
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from importlib.metadata import version
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
QUESTIONS = [
    ("Mỗi năm nhân viên được nghỉ phép bao nhiêu ngày?", "12 ngày", 1),
    ("Làm việc từ xa cần đăng ký thế nào?", "16:00", 2),
]


def serve(sock: socket.socket, directory: str, redis: bool) -> None:
    # Isolate this worker and its extraction subprocesses from the user's .env and library.
    os.chdir(directory)
    for name in list(os.environ):
        if name.startswith("VEGRAG_") and not (redis and name == "VEGRAG_REDIS_URL"):
            del os.environ[name]
    os.environ["PYTHONPATH"] = str(ROOT)
    import uvicorn

    server = uvicorn.Server(
        uvicorn.Config("src.api.main:app", log_level="warning", access_log=False)
    )
    server.run(sockets=[sock])


@contextmanager
def temporary_server(redis: bool) -> Iterator[str]:
    with tempfile.TemporaryDirectory() as directory, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}/api/v1"
        proc = multiprocessing.get_context("spawn").Process(
            target=serve, args=(sock, directory, redis)
        )
        proc.start()
        try:
            with httpx.Client(trust_env=False, timeout=2) as client:
                for _ in range(100):
                    if not proc.is_alive():
                        raise RuntimeError("Server startup failed")
                    try:
                        health = client.get(url + "/health").raise_for_status().json()
                    except httpx.TransportError:
                        time.sleep(0.1)
                        continue
                    if health["mode"] != "lexical" or health["generator"] != "extractive":
                        raise RuntimeError("Unexpected server profile")
                    break
                else:
                    raise TimeoutError("Server readiness timeout")
            yield url
        finally:
            proc.terminate()
            proc.join(10)
            if proc.is_alive():
                proc.kill()
                proc.join()


async def session(client: httpx.AsyncClient) -> None:
    token = (await client.post("/sessions")).raise_for_status().json()["token"]
    client.headers["Authorization"] = "Bearer " + token


async def ingest(client: httpx.AsyncClient, active: asyncio.Event) -> dict:
    """Each client has one document. Track the observed processing window via public APIs."""
    (await client.post("/demo")).raise_for_status()
    async with asyncio.timeout(60):
        while True:
            doc = (await client.get("/documents")).raise_for_status().json()[0]
            if doc["status"] == "processing":
                active.set()
            elif doc["status"] in ("failed", "partial", "ready"):
                active.clear()
                if doc["status"] != "ready":
                    raise RuntimeError(f"Demo ingestion failed: {doc['error']}")
                return doc
            await asyncio.sleep(0.025)


async def background(client: httpx.AsyncClient, active: asyncio.Event, stop: asyncio.Event) -> int:
    count = 0
    while not stop.is_set():
        doc = await ingest(client, active)
        count += 1
        (await client.delete("/documents/" + doc["id"])).raise_for_status()
    return count


async def ask(client: httpx.AsyncClient, doc: dict, index: int) -> tuple[float, float, bool]:
    question, expected, page = QUESTIONS[index % len(QUESTIONS)]
    payload = {"query": question, "document_ids": [doc["id"]]}
    start = time.perf_counter()
    first = None
    complete = None
    async with client.stream("POST", "/ask", json=payload) as response:
        response.raise_for_status()
        async for line in response.aiter_lines():
            elapsed = (time.perf_counter() - start) * 1000
            if complete is not None:
                raise ValueError("event after final")
            event = json.loads(line)
            if event["type"] == "error":
                raise ValueError("stream error")
            if event["type"] == "content" and event["data"].strip() and first is None:
                first = elapsed
            if event["type"] == "final":
                result = event["data"]
                if result["status"] != "answered" or expected not in result["answer"]:
                    raise ValueError("unexpected answer")
                if not any(
                    source["document_id"] == doc["id"]
                    and source["version"] == doc["version"]
                    and f"[{source['id']}]" in result["answer"]
                    and expected in source["text"]
                    and any(region["page"] == page for region in source["regions"])
                    for source in result["sources"]
                ):
                    raise ValueError("missing citation")
                # Cache hits can return a final answer without a preceding content event.
                complete = (
                    first if first is not None else elapsed,
                    elapsed,
                    result["trace"]["cache_hit"],
                )
    if complete is None:
        raise ValueError("missing final event")
    return complete


def percentiles(times: list[float]) -> dict[str, float]:
    values = sorted(times)
    return {
        f"p{p}": round(values[math.ceil(p * len(values) / 100) - 1], 2) for p in (50, 95) if values
    }


@dataclass
class Samples:
    first: list[float] = field(default_factory=list)
    final: list[float] = field(default_factory=list)
    errors: Counter[str] = field(default_factory=Counter)
    cache_hits: int = 0
    overlapping: int = 0


async def phase(
    client: httpx.AsyncClient, doc: dict, load: httpx.AsyncClient | None, users: int, requests: int
) -> dict:
    samples = Samples()
    active, stop = asyncio.Event(), asyncio.Event()
    queue = iter(range(requests))

    async def worker() -> None:
        for index in queue:
            samples.overlapping += int(active.is_set())
            try:
                first, final, cached = await ask(client, doc, index)
                samples.first.append(first)
                samples.final.append(final)
                samples.cache_hits += int(cached)
            except httpx.HTTPStatusError as exc:
                samples.errors[str(exc.response.status_code)] += 1
            except (httpx.TransportError, json.JSONDecodeError, KeyError) as exc:
                samples.errors[type(exc).__name__] += 1
            except ValueError as exc:
                samples.errors[str(exc)] += 1

    async with asyncio.TaskGroup() as group:
        if load:
            bg = group.create_task(background(load, active, stop))
            await asyncio.wait_for(active.wait(), timeout=30)
        start = time.perf_counter()
        await asyncio.gather(*(worker() for _ in range(users)))
        duration = time.perf_counter() - start
        stop.set()

    return {
        "concurrency": users,
        "ingesting": bool(load),
        "completed_ingestions": bg.result() if load else 0,
        "starts_during_processing": samples.overlapping,
        "requests": requests,
        "errors": dict(samples.errors),
        "successes": len(samples.final),
        "cache_hits": samples.cache_hits,
        "successful_rps": round(len(samples.final) / duration, 2),
        "ttft_ms": percentiles(samples.first),
        "final_ms": percentiles(samples.final),
    }


async def measure(url: str, requests: int, redis: bool) -> dict:
    async with (
        httpx.AsyncClient(base_url=url, trust_env=False, timeout=30) as client,
        httpx.AsyncClient(base_url=url, trust_env=False, timeout=30) as load,
    ):
        await session(client)
        await session(load)
        try:
            start = time.perf_counter()
            doc = await ingest(client, asyncio.Event())
            ready = round((time.perf_counter() - start) * 1000, 2)
            for i in range(8):
                _, _, cached = await ask(client, doc, i)
                if i >= len(QUESTIONS) and cached != redis:
                    raise RuntimeError("Unexpected cache behavior in warmup")
            rows = [
                await phase(client, doc, load if mixed else None, users, requests)
                for mixed in (False, True)
                for users in (1, 2, 4)
            ]
        finally:
            for workspace in (client, load):
                (await workspace.delete("/sessions/current")).raise_for_status()
    return {
        "system": platform.system(),
        "machine": platform.machine(),
        "logical_cpus": os.cpu_count(),
        "python": platform.python_version(),
        "dependencies": {
            p: version(p)
            for p in ["uvicorn", "httpx", "fastapi", "pymupdf"] + (["redis"] if redis else [])
        },
        "profile": "cpu/lexical/extractive",
        "redis": redis,
        "demo_sha256": hashlib.sha256((ROOT / "data/handbook.pdf").read_bytes()).hexdigest(),
        "pages": doc["pages"],
        "chunks": doc["chunks"],
        "demo_ready_ms": ready,
        "phases": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--requests", type=int, default=200, help="Requests per phase")
    parser.add_argument("--redis", action="store_true", help="Use a disposable VEGRAG_REDIS_URL")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.requests < 4:
        parser.error("Use at least 4 requests per phase")
    if args.redis and not os.environ.get("VEGRAG_REDIS_URL"):
        parser.error("--redis requires an explicit VEGRAG_REDIS_URL")
    with temporary_server(args.redis) as url:
        result = asyncio.run(measure(url, args.requests, args.redis))
    report = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.write_text(report, encoding="utf-8")
    else:
        sys.stdout.write(report)
    if any(row["errors"] for row in result["phases"]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
