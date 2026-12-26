"""Profile the full configured pipeline in a disposable workspace with the demo PDF."""

import argparse
import json
import math
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from src.api.main import create_app
from src.core.config import Settings

CASES = [
    ("Mỗi năm nhân viên được nghỉ phép bao nhiêu ngày?", "12 ngày"),
    ("Làm việc từ xa cần đăng ký trước mấy giờ?", "16:00"),
    ("Mỗi nhân viên được làm việc từ xa tối đa bao nhiêu ngày mỗi tuần?", "2 ngày"),
    ("Tiền thưởng Tết là bao nhiêu?", None),
]


def run(client: TestClient, n: int) -> dict:
    root = "/api/v1"
    token = client.post(root + "/sessions").json()["token"]
    client.headers["Authorization"] = "Bearer " + token
    start = time.perf_counter()
    doc = client.post(root + "/demo").raise_for_status().json()
    while True:
        row = client.get(root + "/documents").raise_for_status().json()[0]
        if row["status"] == "ready":
            break
        if row["status"] == "failed" or time.perf_counter() - start > 300:
            raise RuntimeError(row["error"] or "Timeout")
        time.sleep(0.1)
    elapsed = round(time.perf_counter() - start, 3)

    def ask(i: int) -> dict:
        q, target = CASES[i % len(CASES)]
        begin = time.perf_counter()
        body = {"query": q, "document_ids": [doc["id"]]}
        response = client.post(root + "/ask", json=body).raise_for_status()
        last = json.loads(response.text.splitlines()[-1])
        if last["type"] != "final":
            raise RuntimeError(last["message"])
        result = last["data"]
        correct = (
            (target in result["answer"] and bool(result["sources"]))
            if target
            else result["status"] == "abstained"
        )
        assert all(
            s["version"] == doc["version"] and s["document_id"] == doc["id"]
            for s in result["sources"]
        )
        return dict(
            case=i % len(CASES),
            elapsed_ms=round(1000 * (time.perf_counter() - begin), 2),
            status=result["status"],
            matched=correct,
            trace=result["trace"],
        )

    first = ask(0)
    phases = []
    for size in [1, 2, 4]:
        with ThreadPoolExecutor(size) as pool:
            records = list(pool.map(ask, range(n)))
        times = sorted(r["elapsed_ms"] for r in records)
        phases.append(
            dict(
                concurrency=size,
                n=n,
                matches=sum(r["matched"] for r in records),
                p50=statistics.median(times),
                p95=times[math.ceil(n * 0.95) - 1],
                requests=records,
            )
        )
    client.delete(root + "/sessions/current").raise_for_status()
    return dict(ingest_s=elapsed, cold=first, phases=phases)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--requests", type=int, default=8)
    args = parser.parse_args()
    with TemporaryDirectory() as d:
        cfg = Settings(data_dir=Path(d), redis_url=None, qdrant_url=None)
        with TestClient(create_app(cfg)) as client:
            report = run(client, args.requests)
        report["profile"] = {
            k: getattr(cfg, k)
            for k in ("mode", "device", "rerank", "generator", "model", "context_tokens")
        }
        report["tokenizer"] = cfg.tokenizer_dir.name if cfg.tokenizer_dir else None
        args.output.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n")
        print(
            report["profile"],
            report["ingest_s"],
            [(r["matches"], r["p50"], r["p95"]) for r in report["phases"]],
        )
