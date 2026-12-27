# Local models and hardware

The CPU configuration uses BM25 and verbatim excerpts. The neural options are independent. Use BGE with extractive answers, lexical retrieval with Ollama, or both. Indexes and any previously downloaded models stay on disk until you remove them. A different embedding setup needs a new workspace. Keep the working directory at the repository root. The web UI must have been built or installed from the release bundle.

## Neural retrieval

Install the locked neural dependencies with Python 3.12. Choose a PyTorch build compatible with the machine. The recorded CUDA test used Linux x86-64, PyTorch 2.11.0+cu130 and an NVIDIA GeForce RTX 5070 Laptop GPU with 8 GiB of VRAM. Allow space for packages and about 4.6 GB of BGE files. On Windows, use WSL2 or adapt the shell commands.

```bash
uv sync --locked --extra neural
.venv/bin/python scripts/fetch_models.py bge-m3 bge-reranker-v2-m3
export VEGRAG_DATA_DIR=.var/neural
export VEGRAG_MODE=hybrid
export VEGRAG_RERANK=true
export VEGRAG_DEVICE=cuda
```

The [fetcher](../scripts/fetch_models.py) verifies a [SHA-256 manifest](../scripts/model_files.json). It never executes model repository code. Default local Qdrant requires no service. For remote Qdrant or Redis see [containers](containers.md). Modes are `lexical`, `dense`, `sparse`, `bge` (dense and sparse), `dense_lexical` and `hybrid` (all three). Fusion is `rrf` or `weighted`. Start with dense alone and no reranker for a cheaper neural baseline. Read the [measured trade-offs](retrieval.md) before assuming more stages help.

## Optional generation

Use a local Ollama server. For the measured combined configuration, continue in the same terminal after installing the neural dependencies. If using lexical retrieval with Ollama alone, the neural extra is only needed for the optional tokenizer.

```bash
ollama pull qwen2.5:7b-instruct
.venv/bin/python scripts/fetch_models.py Qwen2.5-7B-Instruct
export VEGRAG_GENERATOR=ollama
export VEGRAG_MODEL=qwen2.5:7b-instruct
export VEGRAG_TOKENIZER_DIR=models/Qwen2.5-7B-Instruct
export VEGRAG_CONTEXT_TOKENS=4096
.venv/bin/python main.py doctor
.venv/bin/python main.py serve
```

A lean alternative uses `qwen3:4b` with `Qwen3-4B` as its tokenizer directory. Leaving the tokenizer unset makes the generator estimate a conservative byte budget. The paired experiments use that fallback and short evidence. The combined serving experiment uses the Qwen2.5 chat tokenizer. Increase context only after checking memory. Use `.venv/bin/python` after installing extras or repeat the same `uv run --extra` options. Running `uv sync` without extras can remove optional packages.

## Combined serving experiment

[Driver](../benchmarks/neural.py) · [Per-request traces](../benchmarks/results/neural.json)

The driver exercises the FastAPI application with TestClient in a temporary workspace. It ingests the two-page handbook, builds the BGE index, warms the reranker and Qwen through a cold query, then asks four questions twice at each concurrency. A case counts when an expected literal and a source are present or an intentionally absent reward leads to abstention. Every cited version and document must match the uploaded sample. These repeated examples check integration, not generalization.

| Concurrent callers | Literal checks | p50 end to end | p95 end to end |
|---:|---:|---:|---:|
| 1 | 8/8 | 1.50 s | 1.95 s |
| 2 | 8/8 | 2.28 s | 3.26 s |
| 4 | 8/8 | 4.64 s | 4.81 s |

Ingestion took 2.59 s, the first query 4.47 s. Median generation throughput reported by Ollama was 46 tokens/s. Peak whole-device memory observed by polling `nvidia-smi` once per second was 6,812 MiB. Shorter peaks may be missed. The server serializes generation. With eight requests per row, p95 is the slowest observed request. A first run caught a rejection of `16:00` in a time-of-day question. The clock parser now handles this form independently of durations. This is a regression test for that change.

Run `.venv/bin/python -m benchmarks.neural .var/neural.json` with the exported settings above and an existing `.var` directory. Omit a running web server. The test temporarily disables Redis and uses embedded Qdrant. For the separate HTTP load test, see [performance](performance.md).

| Ollama 0.40.26 model | Quantization | Recorded digest |
|---|---|---|
| `qwen2.5:7b-instruct` | Q4_K_M | `845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e` |
| `qwen3:4b` | Q4_K_M | `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7` |

The default service URL is `http://127.0.0.1:11434`. Set `VEGRAG_OLLAMA_URL` to the server root without `/api/chat`. No fallback sends questions to another model when a service is down.
