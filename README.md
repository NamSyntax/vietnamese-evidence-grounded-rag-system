# Vietnamese Evidence-Grounded RAG System

[Tiếng Việt](README.vi.md) · [Download v1.0.0](https://github.com/NamSyntax/vietnamese-evidence-grounded-rag-system/releases/tag/v1.0.0) · [Demo video](docs/images/demo.webm) · [Mobile view](docs/images/mobile.png) · [Evaluation](docs/evaluation.md)

**VietRAG** lets you ask questions in Vietnamese across local PDFs and check each answer against the original pages. Select a citation to highlight the relevant lines, including passages that span two pages.

The default configuration runs on a CPU, ranks passages with BM25 and quotes the document directly. It works offline after installation, without an API key or a separate database server.

![A Vietnamese leave policy question beside the highlighted answer in the employee handbook](docs/images/demo.png)

## Quick start

Choose one installation method. The commands below use a Linux shell.

### Docker Compose

The image includes the web app and Vietnamese OCR data for scanned pages. The first build requires internet access.

```sh
git clone https://github.com/NamSyntax/vietnamese-evidence-grounded-rag-system.git
cd vietnamese-evidence-grounded-rag-system
docker compose up --build -d
```

Use `docker compose ps` to check readiness and `docker compose down` to stop the service. The data volume persists. See the [container guide](docs/containers.md) for Podman and optional services.

### Python with the prebuilt web app

Install Python 3.12 and [uv](https://docs.astral.sh/uv/). Download [vietrag.tar.gz](https://github.com/NamSyntax/vietnamese-evidence-grounded-rag-system/releases/download/v1.0.0/vietrag.tar.gz) and [SHA256SUMS](https://github.com/NamSyntax/vietnamese-evidence-grounded-rag-system/releases/download/v1.0.0/SHA256SUMS) into the same directory. Run these commands from that directory.

```sh
sha256sum --check SHA256SUMS
mkdir vietrag-1.0.0
tar -xzf vietrag.tar.gz -C vietrag-1.0.0
cd vietrag-1.0.0
uv sync --locked --no-dev
.venv/bin/python main.py doctor
.venv/bin/python main.py serve
```

For scans, [install Vietnamese OCR data](docs/ingestion.md) and set `TESSDATA_PREFIX` before starting the server. Git checkouts and GitHub's **Source code** archives require a [frontend build](#development).

## Check an answer

Open [VietRAG](http://127.0.0.1:8000), select **Thử tài liệu mẫu** and ask the following question.

> Mỗi năm nhân viên được nghỉ phép bao nhiêu ngày?

Select citation **1**. The highlighted text in the fictional handbook gives **12 paid working days** and explains how the first year is calculated.

### See what happens when a page is missing

1. Upload [across-pages.pdf](data/across-pages.pdf). Select only this document and ask **Thư viện giữ sách đã đặt cho bạn đọc trong bao nhiêu giờ?**
2. Open citation **1**. Page 1 introduces the rule. Choose **Trang 2** to see the **48-hour** hold period and when it starts.
3. In **Thư viện**, open **Chi tiết → Thay tài liệu** and choose [first-page.pdf](data/first-page.pdf). Wait for indexing, then repeat the question.
4. With the second page gone, the app reports **Chưa đủ căn cứ** (insufficient evidence). The previous citation is cleared.

With the Python installation, you can also ask from a second terminal in the project directory. The CLI connects to the running server and revokes its temporary session after the response.

```sh
.venv/bin/python main.py ask "Thư viện giữ sách đã đặt cho bạn đọc trong bao nhiêu giờ?" data/across-pages.pdf
```

## Configuration and data

| Area | Behavior |
|---|---|
| [PDF ingestion](docs/ingestion.md) | Text, simple tables and OCR results retain page coordinates. A replacement becomes active only after indexing succeeds. |
| [Retrieval](docs/retrieval.md) | Search the selected documents with Vietnamese BM25. Optional BGE-M3 dense and sparse retrieval, rank fusion and reranking run locally. |
| [Answer generation](docs/models.md) | Use verbatim passages or enable Qwen through Ollama. The verifier checks proposed quotes, source IDs, numbers, units and negation. |
| [API](docs/api.md) | The browser and CLI share a versioned FastAPI service. Explore the [interactive API](http://127.0.0.1:8000/docs) while the server is running. |

Run one server per data directory on a trusted machine. The browser stores a session token in the tab. Closing the tab leaves the documents on the server until expiry, which defaults to 24 hours. Choose **Xóa phiên làm việc** to revoke access immediately and start cleanup. See [architecture and privacy](docs/architecture.md) and the [configuration example](.env.example).

## Evaluation

**Check the source before relying on an answer.** A citation can open the correct page while missing a condition or exception. For legal documents, VietRAG does not determine whether a provision is in force.

| Test | Result | What was measured |
|---|---|---|
| [PDF coverage](docs/ingestion.md) | 607/607 pages | Each page in seven public PDFs yielded an evidence region. OCR errors can still occur. |
| [Retrieval](docs/retrieval.md) | BM25 194/238 · Hybrid with reranking 215/238 | Reference coverage in the top eight passages. An alternative splitting strategy reached 229/238. |
| [Context sent to the generator](docs/audit.md) | 195/238 questions | Each reference retained at least 90% of its five-word sequences from the correct PDF after context packing. |
| [Evidence removal](docs/evaluation.md) | 7/24 answered correctly · 19/24 correct abstentions · 5/24 passed both | Each synthetic question was tested with a relevant passage and a distractor, then with the distractor alone. Scoring was automatic, without independent human review. |

| Serving test | End-to-end p95 | Workload |
|---|---|---|
| [CPU over HTTP](docs/performance.md) | 16.83 ms | Four concurrent requests, warm indexes, no Redis or background ingestion. |
| [BGE and Qwen2.5 7B](docs/models.md) | 1.95 s with one caller · 4.81 s with four | FastAPI TestClient on an 8 GiB laptop GPU, eight requests per configuration. |

Both latency tests used the two-page handbook. Larger documents and different hardware can change the results.

## Development

From a checkout, use Python 3.12, uv and Node.js 24.15 or later. Build the UI before starting the server.

```sh
uv sync --locked --extra vector --extra cache
(cd frontend && npm ci && npm run build)
.venv/bin/python main.py serve
```

Run the checks from the project directory in a second terminal.

```sh
.venv/bin/ruff check src tests scripts benchmarks main.py
.venv/bin/mypy src main.py
.venv/bin/python -m pytest -q
(cd frontend && npm test && npx playwright install chromium && npm run test:e2e)
```

Optional integration tests require [Redis and Qdrant](docs/containers.md), [OCR data](docs/ingestion.md), [model weights](docs/models.md) or the [public corpus](docs/audit.md). See the [pre-v1 research](docs/research-2026-12/README.md), [upgrade guide](docs/architecture.md#upgrading-from-07ce38a) and [changelog](CHANGELOG.md).

## License

The project source is licensed under [Apache-2.0](LICENSE). Review the [third-party terms](docs/third-party.md), including PyMuPDF licensing, before deployment or redistribution.
