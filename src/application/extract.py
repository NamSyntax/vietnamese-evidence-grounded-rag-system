"""An isolated short-lived MuPDF process. Only JSON data crosses the boundary."""

import json
import sys
from dataclasses import asdict
from pathlib import Path

from src.ingestion.pdf_loader import extract_pdf


def main() -> None:
    source, target, ocr, pages = sys.argv[1:]
    try:
        result = asdict(extract_pdf(Path(source), ocr=ocr == "1", max_pages=int(pages)))
    except ValueError as exc:
        result = {"error": str(exc)}
    Path(target).write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
