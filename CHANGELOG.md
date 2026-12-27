# Changelog

## [1.0.0](https://github.com/NamSyntax/vietnamese-evidence-grounded-rag-system/releases/tag/v1.0.0) · 2026-12-28

### Repository history

The 43 commits in this release were originally recorded on 27–28 December 2026 (UTC+7). Their Git dates were redistributed across 21–27 December after publication. The dates represent the order of changes. The release date, research dates and recorded benchmark results are unchanged. The tag now points to the rewritten history. If you already have the original tag, keep a local backup of your work before refreshing it.

### Added

- React and PDF.js workspace with Vietnamese text, cross-page highlights, per-document selection, cancellation and mobile navigation.
- Local CLI and versioned FastAPI endpoints with typed question input, progress events and scoped sessions.
- Durable ingestion jobs, document versions, atomic index publication, revocation and retryable cleanup.
- Selective Vietnamese OCR, reading order, clause continuity and simple table extraction.
- Local BM25, optional BGE-M3 dense and sparse channels, rank fusion, bounded follow-up and optional reranking.
- Extractive answers and optional structured Ollama generation with per-claim verification and explicit abstention.
- Reproducible fixtures, public-corpus audit, paired evidence-removal experiments, load tests and a prebuilt browser release asset.

### Changed

The offline CPU profile is now the default. The app uses a single server with a dedicated SQLite workspace. Redis and external Qdrant are optional. The old Streamlit client, shared collection format, Gemini-based scoring and legacy dependency setup are retired.

### Upgrade

Re-import original PDFs into a new data directory. Old sessions and indexes cannot provide the required source coordinates and ownership. Read the [migration guide](docs/architecture.md#upgrading-from-07ce38a) before replacing an existing installation.

### Limitations

Hard distractors and paraphrases remain challenging. See [evaluation](docs/evaluation.md), [operating constraints](docs/architecture.md) and [third-party notices](docs/third-party.md). The [previous code](https://github.com/NamSyntax/vietnamese-evidence-grounded-rag-system/tree/07ce38ad4535462b8dfb78f4752123343bacc4d1) remains available for comparison.
