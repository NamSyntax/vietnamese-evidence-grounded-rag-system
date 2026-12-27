# Architecture and operations

VietRAG runs on a single trusted machine. One application process owns each data directory. The default path needs Python, the prebuilt web files and local disk. A clean install can answer from PDFs without a model download, API key or database service.

```mermaid
flowchart TD
    Client["React + PDF.js or CLI"] -->|"Bearer + scoped IDs"| API["FastAPI · /api/v1"]
    API --> DB[("SQLite WAL · sessions, jobs, passages, active versions")]
    API --> PDF[("Local PDFs")]
    DB --> Jobs["Single durable job worker"]
    PDF --> Parse["Isolated MuPDF process · optional Vietnamese OCR"]
    Jobs --> Parse
    Parse --> Pieces["Lines, tables, headings, spans across pages"]
    Pieces --> Index["Stage immutable version"]
    Index -->|"Optional BGE dense + sparse"| V[("Embedded or remote Qdrant")]
    Index -->|"Publish after checks"| DB
    API --> Q["Pin session and active versions"]
    Q -->|"Optional scoped final answer"| R[("Redis · 15 min")]
    Q --> Search["BM25, optional vector fusion and reranking"]
    DB --> Search
    V --> Search
    Search --> Pack["Up to one follow-up · fit prompt budget"]
    Pack --> Gen["Verbatim selection or structured Ollama claims"]
    Gen --> Verify["Validate evidence and recheck permissions"]
    R --> Verify
    Verify -->|"NDJSON"| Client
    Client -->|"GET versioned PDF"| API
```

## Evidence and trust

[Domain values](../src/domain.py) carry a document ID, random version, position, text, section path and one or more page regions. PDF page indices start at 1. Rectangles are normalized on the cropped, rotated page. The searchable text may include headings and folded terms. The source excerpt retains the extracted text. One citation can point into two pages. Highlighting covers the supporting passage, sometimes a whole line, even if a model quotes fewer words. OCR text and coordinates can be wrong.

The [query path](../src/application/qa.py) pins the active versions from SQLite before checking the cache. BM25 reuses up to four in-memory scopes. Optional vector searches are filtered by workspace and version. Only the last few user messages can supply a retrieval hint for ambiguous references. Assistant messages provide no facts. A failed referent can trigger clarification. A question can still be ambiguous after expansion.

The [budgeter](../src/generation/generator.py) skips untrusted instruction patterns and overlong passages. With a supplied Qwen tokenizer it measures the chat template, otherwise it uses a conservative UTF-8 estimate for Ollama. It reserves 896 tokens including 768 for output. Template differences can affect real token counts. The extractive path uses a character estimate. See [retrieval](retrieval.md) for the separate BGE evaluation budget.

* The default extracts text when an individual sentence plus its heading covers enough terms and the requested type of information. The threshold is a rule, never a confidence score. Multi-part questions are split heuristically. Similar conflicting quantities can trigger a comparison with both excerpts.
* Ollama proposes structured claims with an excerpt and a packed source number. The verifier checks quote membership, overlapping terms, numbers, selected units, negation and some conditions. Unsupported rows are discarded. No surviving row leads to an abstention. A valid link can still point to a sentence that answers a different question. Always inspect exceptions and scope.
* The API sends progress immediately. Content events come from an already checked answer. Only the final event supplies the complete answer, citations and timing. There is no stream of unchecked model tokens. A failed service is reported as an error, separately from an abstention.

## State, recovery and deletion

[Library](../src/infrastructure/library.py) initializes SQLite schema version 1 and refuses a newer schema. A single file lock protects the worker. [Jobs](../src/application/jobs.py) stage a PDF under a random UUID. The parser runs out of process with a timeout. A job can retry an indexing error once. A restarted server requeues interrupted work with an attempt cap. It cleans abandoned parser directories and orphaned UUID files in the dedicated PDF directory. Use a dedicated data directory.

A replacement can be queued while the old version remains active. A transaction stores passages, switches the active pointer and records cleanup of the retired version. If an index batch fails the old document remains readable. Uploading the same PDF as a new document creates a separate identity. The service checks scoped versions before returning cached content, before inference and as results are sent.

Deleting a document or session immediately revokes access in SQLite. Pending extraction is cancelled. A durable cleanup queue removes files, vectors, memory indexes and cache entries. HTTP 202 means cleanup is pending, including cases where a service is offline or indexing is busy. Restore the service and let the worker retry. HTTP 204 means cleanup for the request completed. Session expiration is checked on reads and scheduled for collection by the worker. This is logical deletion. Copies in backups, client downloads, clipboard contents and physical disk remnants are outside this guarantee.

## Deployment boundary

* The browser keeps a bearer token in tab-scoped session storage. Conversations and PDF bytes are in memory. Reloading clears the UI history and reuses the session if still valid. Closing a tab alone leaves data on the server until expiration. Use **Xóa phiên làm việc** before leaving. The CLI creates a temporary session and revokes it after the answer.
* The generated token is a capability. Anyone who can reach the service can create a session and consume resources. Keep the listener on loopback. There is no organization login, TLS termination, external rate limiter or hostile-file sandbox. Files, extracted text, embeddings and optional cached answers can contain sensitive data. Restrict filesystem and service access.
* With default settings the application sends no documents to external services. An optional Ollama endpoint receives the question and selected passages. Remote Qdrant receives vectors and identifiers. Redis receives scoped keys and final answers with sources. A cache read or write failure falls back to computation. Cache deletion failures leave cleanup pending. Use trusted endpoints.
* A single worker services ingestion. Queries are bounded separately. The BGE adapter serializes model operations and the generator limits Ollama to one request at a time. A full admission queue returns HTTP 409 with Retry-After. Cancellation prevents publication of an incomplete result. Already dispatched native work or remote inference can continue until the provider stops.
* The default session lasts 24 hours. Limits are 20 PDFs per session, 40 MiB per PDF, 500 pages, 1,200 seconds for extraction, four concurrent queries and 1,500 characters per question. See [settings](../src/core/config.py) for exact ranges. A single oversized page can consume significant resources within those bounds.

## Upgrading from 07ce38a

Save any original PDFs you intend to keep and stop the previous processes. Leave their data and Qdrant collections intact for rollback. Use a fresh clone, new data directory, new browser session and the new [configuration example](../.env.example). Re-import source PDFs. Old shared collections and chat histories lack the versioned region and permission data needed for safe migration. Changing embedding weights, storage backend or schema requires a fresh workspace and re-import. Never run two server workers on one workspace. For rollback run the old checkout with its original data in isolation.
