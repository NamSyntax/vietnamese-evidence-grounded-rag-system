"""Local command line for the same versioned API used by the browser."""

import argparse
import json
import time
from importlib.util import find_spec
from pathlib import Path

import httpx

from src.core.config import Settings


def doctor(settings: Settings) -> bool:
    from src.ingestion.pdf_loader import _ocr_data

    checks = {
        "Web UI (npm run build)": (settings.static_dir / "index.html").is_file(),
        "Demo": Path("data/handbook.pdf").is_file(),
    }
    if settings.mode != "lexical" or settings.rerank or settings.tokenizer_dir:
        for package in ["transformers", "torch", "qdrant_client"]:
            checks[package] = find_spec(package) is not None
    if settings.mode != "lexical":
        checks["BGE-M3"] = (settings.model_dir / "bge-m3" / "sparse_linear.pt").is_file()
    if settings.rerank:
        checks["Reranker"] = (
            settings.model_dir / "bge-reranker-v2-m3" / "model.safetensors"
        ).is_file()
    if settings.tokenizer_dir:
        checks["Tokenizer"] = (settings.tokenizer_dir / "tokenizer.json").is_file()
    if settings.redis_url:
        checks["Redis client"] = find_spec("redis") is not None
    if settings.generator == "ollama":
        try:
            data = (
                httpx.get(settings.ollama_url.rstrip("/") + "/api/tags", timeout=5, trust_env=False)
                .raise_for_status()
                .json()
            )
            checks[settings.model] = any(m["name"] == settings.model for m in data["models"])
        except (httpx.HTTPError, ValueError, KeyError):
            checks["Ollama"] = False
    print(f"{settings.mode} / {settings.generator} · {settings.data_dir}")
    for name, ok in checks.items():
        print("[OK]" if ok else "[MISSING]", name)
    if settings.ocr:
        print("Optional OCR:", _ocr_data() or "set TESSDATA_PREFIX for scans")
    return all(checks.values())


def ask(client: httpx.Client, question: str, files: list[Path], timeout: int) -> dict:
    token = client.post("sessions").raise_for_status().json()["token"]
    client.headers["Authorization"] = "Bearer " + token
    try:
        for path in files:
            with path.open("rb") as stream:
                client.post(
                    "documents", files={"file": (path.name, stream, "application/pdf")}
                ).raise_for_status()
        if not files:
            client.post("demo").raise_for_status()
        until = time.monotonic() + timeout
        while True:
            docs = client.get("documents").raise_for_status().json()
            if any(d["status"] == "failed" for d in docs):
                raise RuntimeError(next(d["error"] for d in docs if d["status"] == "failed"))
            if docs and all(d["status"] in {"ready", "partial"} for d in docs):
                break
            if time.monotonic() > until:
                raise TimeoutError("Ingestion timed out")
            time.sleep(0.25)
        for doc in docs:
            for warning in doc["warnings"]:
                print(warning)
        body = {"query": question, "document_ids": [d["id"] for d in docs]}
        with client.stream("POST", "ask", json=body) as stream:
            stream.raise_for_status()
            for line in stream.iter_lines():
                event = json.loads(line)
                if event["type"] == "error":
                    raise RuntimeError(event["message"])
                if event["type"] == "final":
                    return event["data"]
        raise RuntimeError("Incomplete response")
    finally:
        cleanup = client.delete("sessions/current").raise_for_status()
        if cleanup.status_code == 202:
            print("Access revoked. Cleanup pending.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor", help="Check configured local prerequisites")
    serve = sub.add_parser("serve", help="Run a single local server")
    serve.add_argument("--port", type=int, default=8000)
    one = sub.add_parser(
        "ask",
        help="Ask once, then revoke the temporary session. Uses the sample if no file is given.",
    )
    one.add_argument("question")
    one.add_argument("pdf", type=Path, nargs="*")
    one.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if args.command == "doctor":
        raise SystemExit(0 if doctor(Settings()) else 1)
    if args.command == "serve":
        import uvicorn

        uvicorn.run("src.api.main:app", host="127.0.0.1", port=args.port)
        return
    try:
        with httpx.Client(
            base_url=f"http://127.0.0.1:{args.port}/api/v1/", trust_env=False, timeout=180
        ) as client:
            answer = ask(
                client, args.question, args.pdf, Settings().ingest_timeout * max(1, len(args.pdf))
            )
        print(answer["answer"])
        for source in answer["sources"]:
            pages = sorted({r["page"] for r in source["regions"]})
            print(
                f"[{source['id']}] {source['name']} · {source['heading']} · trang {', '.join(map(str, pages))}"
            )
    except (OSError, httpx.HTTPError, RuntimeError) as exc:
        parser.exit(1, str(exc) + "\n")


if __name__ == "__main__":
    main()
