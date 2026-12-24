"""Explicit, checksummed downloads for optional local encoders and Qwen tokenizers."""

import argparse
import hashlib
import json
import shutil
import tempfile
from pathlib import Path
from urllib.request import urlopen

MODELS = {
    "bge-m3": ("BAAI", "5617a9f61b028005a4858fdac845db406aefb181"),
    "bge-reranker-v2-m3": ("BAAI", "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"),
    "Qwen3-4B": ("Qwen", "1cfa9a7208912126459214e8b04321603b3df60c"),
    "Qwen2.5-7B-Instruct": ("Qwen", "a09a35458c702b33eeacc393d103063234e8bc28"),
}
FILES = json.loads(Path(__file__).with_name("model_files.json").read_text())


def verify(path: Path, digest: str) -> None:
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            raise SystemExit(f"Unexpected SHA-256 for {path}, check your files before retrying.")


def fetch(root: Path, model: str) -> None:
    namespace, revision = MODELS[model]
    directory = root / model
    directory.mkdir(exist_ok=True, parents=True)
    for name, digest in FILES[model].items():
        path = directory / name
        print(path, flush=True)
        if path.is_file():
            verify(path, digest)
            continue
        url = f"https://huggingface.co/{namespace}/{model}/resolve/{revision}/{name}"
        with tempfile.TemporaryDirectory(dir=directory) as tmp:
            target = Path(tmp) / name
            with urlopen(url, timeout=120) as response, target.open("wb") as stream:
                shutil.copyfileobj(response, stream, 1024**2)
            verify(target, digest)
            target.replace(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models", nargs="+", choices=MODELS)
    parser.add_argument("--directory", type=Path, default=Path("models"))
    args = parser.parse_args()
    for model in args.models:
        fetch(args.directory, model)
