"""Exercise the full public seven-file PDF corpus with real OCR, in isolated processes."""

import argparse
import json
import runpy
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from src.ingestion.pdf_loader import extract_pdf


def measure(path: Path) -> dict[str, object]:
    start = time.perf_counter()
    result = extract_pdf(path)
    elapsed = time.perf_counter() - start
    pages = {region.page for passage in result.passages for region in passage.regions}
    if path.name.startswith("33751"):
        clauses = [
            p for p in result.passages if "Thời hạn cấp giấy phép môi trường được tính" in p.text
        ]
        assert any(
            "30 ngày" in p.text
            and "hồ sơ hợp lệ" in p.text
            and {r.page for r in p.regions} == {41, 42}
            for p in clauses
        ), "Row 49 must retain the rule, deadline and both PDF regions"
    elif path.name.startswith(("59", "72")):
        assert len(result.ocr_pages) > 0.9 * result.pages, "Missing OCR evidence in a scanned PDF"
    return {
        "input": path.name,
        "pages": result.pages,
        "pages_with_evidence": len(pages),
        "ocr_pages": len(result.ocr_pages),
        "passages": len(result.passages),
        "max_chars": max(len(p.text) for p in result.passages),
        "warnings": result.warnings,
        "seconds": round(elapsed, 2),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path)
    parser.add_argument("--workers", type=int, default=1, choices=range(1, 5))
    parser.add_argument("--output", type=Path, default=Path("ingestion.json"))
    args = parser.parse_args()
    manifest = Path(__file__).resolve().parents[1] / "docs" / "research-2026-12" / "reproduce.py"
    audit = runpy.run_path(str(manifest))
    audit["inputs"](args.corpus)
    pdfs = [args.corpus / name for name in audit["FILES"] if name.endswith(".pdf")]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(measure, pdfs))
    args.output.write_text(
        json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(args.output)


if __name__ == "__main__":
    main()
