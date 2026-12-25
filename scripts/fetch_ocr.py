"""Fetch one checksummed Vietnamese OCR language pack outside the repository."""

import argparse
import hashlib
import tempfile
import time
from urllib.error import URLError
from pathlib import Path
from urllib.request import urlopen

PACKS = {
    "fast": (
        "87416418657359cb625c412a48b6e1d6d41c29bd",
        "79df64caf7bcfb2a27df5042ecb6121e196eada34da774956995747636d5bfa1",
    ),
    "best": (
        "e12c65a915945e4c28e237a9b52bc4a8f39a0cec",
        "b6b49293d95d0b6dbd8780174627e82c75be957b6f4ed9862155540d6b00bb45",
    ),
}


def fetch(directory: Path, model: str) -> Path:
    revision, digest = PACKS[model]
    urls = (
        f"https://raw.githubusercontent.com/tesseract-ocr/tessdata_{model}/{revision}/vie.traineddata",
        f"https://cdn.jsdelivr.net/gh/tesseract-ocr/tessdata_{model}@{revision}/vie.traineddata",
    )
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "vie.traineddata"
    if path.exists():
        if hashlib.sha256(path.read_bytes()).hexdigest() == digest:
            return path
        raise SystemExit(f"Refusing to replace a different OCR model in {directory}")
    for attempt in range(5):
        try:
            with urlopen(urls[attempt % len(urls)], timeout=60) as response:
                data = response.read(32 * 1024 * 1024)
            break
        except (URLError, TimeoutError) as exc:
            if attempt == 4:
                raise SystemExit("Unable to download Vietnamese OCR data") from exc
            time.sleep(2**attempt)
    if hashlib.sha256(data).hexdigest() != digest:
        raise SystemExit("Unexpected SHA-256 for the downloaded OCR model")
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        verified = Path(tmp) / path.name
        verified.write_bytes(data)
        verified.replace(path)
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--model", choices=PACKS, default="fast")
    args = parser.parse_args()
    print(fetch(args.directory, args.model).resolve())
