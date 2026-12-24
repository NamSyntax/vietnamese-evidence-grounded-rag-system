"""Compare Tesseract Vietnamese language packs using rasterized pages with a text layer."""

import argparse
import json
import re
import time
import unicodedata
from collections import Counter
from pathlib import Path

import pymupdf


def normalized(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split())


def trigrams(text: str) -> Counter[str]:
    return Counter(text[i : i + 3] for i in range(len(text) - 2))


def compare(root: Path, tessdata: Path, dpi: int) -> None:
    seconds = 0.0
    digits = found = reference = predictions = common = 0
    for part in ("31830", "33751"):
        with pymupdf.open(next(root.glob(part + "*.pdf"))) as doc:
            for number in (2, 41, 42):
                page = doc[number - 1]
                gold = normalized(page.get_text())
                # Full OCR rasterizes the whole page and ignores the existing text layer.
                start = time.perf_counter()
                tp = page.get_textpage_ocr(
                    language="vie", full=True, dpi=dpi, tessdata=str(tessdata)
                )
                observed = normalized(page.get_text(textpage=tp))
                seconds += time.perf_counter() - start
                g, o = trigrams(gold), trigrams(observed)
                reference += g.total()
                predictions += o.total()
                common += (g & o).total()
                numbers = Counter(re.findall(r"\d+", gold))
                digits += numbers.total()
                found += (numbers & Counter(re.findall(r"\d+", observed))).total()
    print(
        json.dumps(
            {
                "model": tessdata.name,
                "dpi": dpi,
                "character_trigram_f1": round(2 * common / (reference + predictions), 4),
                "digit_runs_found": found,
                "digit_runs_total": digits,
                "seconds_per_page": round(seconds / 6, 2),
            }
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("tessdata", type=Path)
    parser.add_argument("--dpi", type=int, default=200)
    args = parser.parse_args()
    compare(args.root, args.tessdata, args.dpi)
