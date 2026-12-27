# Vietnamese Evidence-Grounded RAG System

**VietRAG** is a local reading workspace for Vietnamese PDFs. Ask a question across selected documents, open a citation and inspect the highlighted lines on the original page. A single source can cross a page boundary.

[Tiếng Việt](README.vi.md) · [Download v1.0.0](https://github.com/NamSyntax/vietnamese-evidence-grounded-rag-system/releases/tag/v1.0.0) · [Watch the 21-second demo](docs/images/demo.webm) · [Mobile view](docs/images/mobile.png) · [Evaluation](docs/evaluation.md)

![Vietnamese question with a clickable answer and the corresponding PDF lines highlighted](docs/images/demo.png)

## Try it

With Docker Compose from a checkout, start the application with Vietnamese OCR included.

```sh
git clone https://github.com/NamSyntax/vietnamese-evidence-grounded-rag-system.git
cd vietnamese-evidence-grounded-rag-system
docker compose up --build -d
```

Open [localhost:8000](http://127.0.0.1:8000). Choose **Thử tài liệu mẫu**, then ask **Mỗi năm nhân viên được nghỉ phép bao nhiêu ngày?** Click **[1]** to check “12 ngày” in the fictional handbook. The default uses BM25 and verbatim excerpts on CPU. No API key, vector database server or GPU is required. The first build downloads dependencies. [Container guide](docs/containers.md)

### Run without Docker

Use Python 3.12 and [uv](https://docs.astral.sh/uv/). The `vietrag.tar.gz` release asset contains the tested web build. Extract it into an empty directory, then run the commands below there. When using a Git checkout or GitHub's automatic source archive, first build the web app with Node.js 24.15+ and `(cd frontend && npm ci && npm run build)`.

```sh
uv sync --locked --no-dev
.venv/bin/python main.py doctor
.venv/bin/python main.py serve
```

Shell examples target Linux. For scanned documents, [install the OCR language pack](docs/ingestion.md) and set `TESSDATA_PREFIX` before starting the server. To use BGE-M3, the cross-encoder or Qwen through Ollama, follow the [local model guide](docs/models.md). See [.env.example](.env.example) for available profiles.

### Test a missing page

1. Upload [the two-page library notice](data/across-pages.pdf). Ask **Thư viện giữ sách đã đặt cho bạn đọc trong bao nhiêu giờ?**
2. Follow the citation from the rule on page 1 to **48 giờ** and the start condition on page 2.
3. Select **Thay tài liệu** and choose [the same notice with page 2 removed](data/first-page.pdf). Ask again. The response should now indicate insufficient evidence.
4. Delete the document. Its previous citations can no longer fetch that PDF through the API.

The CLI uses the same API. In a second shell, run `.venv/bin/python main.py ask "Thư viện giữ sách đã đặt cho bạn đọc trong bao nhiêu giờ?" data/across-pages.pdf`. The CLI revokes its temporary session after the response. [Interactive API](http://127.0.0.1:8000/docs) · [API examples](docs/api.md)

## How it works

- PDF text, optional OCR and simple tables become versioned passages with page coordinates. Replacing a PDF publishes a new version only after indexing succeeds.
- Vietnamese BM25 supports folded accents and document identifiers. Optional dense and learned sparse retrieval, rank fusion and reranking run locally. Retrieval, prompt packing and citation membership are measured separately.
- The default returns source text. Optional Ollama generation proposes claims and quotes. The verifier checks source membership and selected factual constraints. The UI distinguishes partial, conflicting, unanswerable and ambiguous requests. **A valid citation does not guarantee that a claim is true.**
- One server owns SQLite and a PDF directory. The browser keeps a tab-scoped token. The default session lifetime is 24 hours. Choose **Xóa phiên làm việc** to revoke access and initiate cleanup. Use the service on a trusted local machine. [Architecture, privacy and migration](docs/architecture.md)

## What we measured

| Experiment | Observed result | Scope |
|---|---|---|
| [PDF coverage](docs/ingestion.md) | 607/607 pages yielded evidence regions | Seven public PDFs. Page coverage does not measure OCR correctness. |
| [Retrieval](docs/retrieval.md) | BM25 194/238, hybrid with reranker 215/238 | Top eight passages, relaxed text coverage. An alternative splitter reached 229/238. |
| [Default prompt](docs/audit.md) | 195/238 with source constraints | All references covered at the 90% five-gram threshold in the aligned source PDF. |
| [Independent stress test](docs/evaluation.md) | 7/24 with both passages, 19/24 correct abstentions, 5/24 strict pairs | Synthetic, closely related distractors. Literal matching and citation checks, no independent human review. |
| [HTTP load](docs/performance.md) | 16.83 ms p95 at four callers without Redis | Warm CPU, two-page demo, no background ingestion. |
| [Neural serving](docs/models.md) | 1.95 s p95 at one caller, 4.81 s at four | Hybrid, reranker and Qwen2.5 7B on an 8 GiB laptop GPU. Eight calls per configuration. |

Use this release to find and check passages. Expect false refusals, incomplete answers and occasional misattribution, particularly on paraphrases, exceptions and similar rules. Legal documents are a test corpus. The system does not determine which law is currently in force.

## Develop and verify

```sh
uv sync --locked --extra vector --extra cache
.venv/bin/ruff check src tests scripts benchmarks main.py
.venv/bin/mypy src main.py
.venv/bin/python -m pytest -q
(cd frontend && npm ci && npm test && npm run build)
```

With the server running, use `cd frontend && npx playwright install chromium && npm run test:e2e`. Additional tests need [services](docs/containers.md), [OCR](docs/ingestion.md), [weights](docs/models.md) or the public corpus. [Reproduction instructions](docs/evaluation.md) · [Pre-v1 experiments](docs/research-2026-12/README.md) · [Changelog](CHANGELOG.md)

Project source is under [Apache-2.0](LICENSE). Review [third-party terms](docs/third-party.md), including PyMuPDF licensing, before redistribution or deployment.
