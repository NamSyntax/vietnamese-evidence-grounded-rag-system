# Third-party components

The [project license](../LICENSE) covers the project authors' code. Dependencies, model weights, fonts and external evaluation materials retain their own terms. This is an inventory of the principal components, not a legal compatibility assessment.

| Component | Where it is used | Upstream terms |
|---|---|---|
| [PyMuPDF and MuPDF](https://pymupdf.readthedocs.io/en/latest/about.html#license-and-copyright) | Required PDF reader and OCR integration | AGPL or commercial terms from Artifex. Review these before distributing, integrating or hosting the application. |
| [Vietnamese tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast) and [tessdata_best](https://github.com/tesseract-ocr/tessdata_best) | Fast is downloaded by the container build. Best is an optional comparison. | Apache-2.0 |
| [BGE-M3](https://huggingface.co/BAAI/bge-m3) | Optional encoder | MIT |
| [bge-reranker-v2-m3](https://huggingface.co/BAAI/bge-reranker-v2-m3) | Optional reranker | Apache-2.0 |
| [Qwen2.5 7B Instruct](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct) and [Qwen3 4B](https://huggingface.co/Qwen/Qwen3-4B) | Optional generation and tokenizers | Apache-2.0 |
| [Ollama](https://github.com/ollama/ollama/blob/main/LICENSE), [Qdrant](https://github.com/qdrant/qdrant/blob/master/LICENSE) and [Redis](https://redis.io/legal/licenses/) | Optional separately installed services | Consult the exact distribution and version, especially for Redis. |
| [React](https://github.com/facebook/react/blob/main/LICENSE), [PDF.js](https://github.com/mozilla/pdf.js/blob/master/LICENSE), [Lucide](https://lucide.dev/license) and Fontsource | Browser application | See the generated `frontend/dist/assets/licenses.md` and PDF.js asset licenses in the release bundle. |
| [Public legal QA corpus](https://huggingface.co/datasets/NamSyntax/Vietnamese-Legal-QA-RAG) and [public benchmark inputs](research-2026-12/reproduce.py) | Evaluation only | Consult each source. The benchmark scripts download the external PDFs and dataset separately. |

The packaged demo PDFs are fictional. [Handbook](../scripts/create_demo.py) and [library](../scripts/create_cross_page.py) generators are provided. The library fixtures use [Roboto](https://github.com/googlefonts/roboto/blob/main/LICENSE). Prebuilt model weights, production PDFs, private workspaces, Redis data and vector indexes are excluded from the GitHub installation bundle. Python and web dependency versions are pinned in [uv.lock](../uv.lock) and [package-lock.json](../frontend/package-lock.json).
