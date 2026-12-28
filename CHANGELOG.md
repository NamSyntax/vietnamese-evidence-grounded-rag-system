# Changelog

## [1.0.0](https://github.com/NamSyntax/vietnamese-evidence-grounded-rag-system/releases/tag/v1.0.0) · 2026-12-28

VietRAG 1.0 brings Vietnamese PDF search, question answering and source inspection into a single local workspace.

### Added

- Select one or more documents, ask a question and open the cited lines in a PDF viewer on desktop or mobile. A citation can span multiple pages.
- Extract native text, simple tables and scanned Vietnamese text. Inspect page warnings and see which pages used OCR.
- Replace a document while keeping the last successfully indexed version available. Interrupted indexing jobs resume after a restart.
- Manage access with expiring sessions. Deleting a document revokes access immediately and queues any cleanup that needs to be retried.
- Use the [CLI and HTTP API](docs/api.md) to ask questions, follow progress and receive answers with versioned citations.
- Reproduce [retrieval experiments](docs/retrieval.md), [evidence removal tests](docs/evaluation.md) and [HTTP load measurements](docs/performance.md) with the included scripts.

### Changed

- CPU-based BM25 retrieval and verbatim excerpts are now the default. BGE-M3 hybrid retrieval, reranking, Qwen via Ollama and Redis caching are optional.
- A React and PDF.js interface replaces Streamlit. The Python server serves the built interface and API on the same port.
- Answer checks now validate citation IDs against the supplied passages and check selected numeric, unit and negation constraints.

### Breaking changes and migration

- API clients must use `/api/v1`, request a session token and specify the document IDs for each question. The answer endpoint returns newline-delimited JSON.
- Sessions and indexes from the [pre-1.0 prototype](https://github.com/NamSyntax/vietnamese-evidence-grounded-rag-system/tree/07ce38ad4535462b8dfb78f4752123343bacc4d1) are incompatible with the new storage format. Keep the old data for rollback, choose a fresh data directory and import the original PDFs again. See the [migration guide](docs/architecture.md#upgrading-from-07ce38a).

### Known limitations

Run VietRAG on a trusted machine with a single server process per workspace. OCR can misread scans, and similar passages can lead to incorrect answers or unnecessary refusals. See [evaluation results](docs/evaluation.md) and [deployment constraints](docs/architecture.md#deployment-boundary).
